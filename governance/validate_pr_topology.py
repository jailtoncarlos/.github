"""Verifica a topologia de issues de um PR sem alterar o GitHub."""
import argparse
from bisect import bisect_right
import json
import os
import re
import subprocess
from pathlib import Path


class Unverified(Exception):
    """A API ou a identidade do PR não pôde ser confirmada."""


REPO = r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+'
TOKEN = rf'(?:https://github\.com/{REPO}/issues/[1-9]\d*|(?:{REPO})?#[1-9]\d*)'
REF = re.compile(rf'(?<![\w/._@#:-]){TOKEN}(?![\w/-])', re.IGNORECASE)
CLOSE = re.compile(
    rf'(?<![\w-])(?:close[ds]?|fix(?:e[ds])?|resolve[ds]?)'
    rf'(?:\s*:)?\s+({TOKEN}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+){TOKEN})*)',
    re.IGNORECASE,
)
LEGACY_FEATURE = {'level:feature', 'nivel:feature', 'type:feature'}
LEGACY_NON_FEATURE = {
    'Task': {'level:task', 'nivel:task', 'type:task'},
    'Bug': {'level:bug', 'nivel:bug', 'type:bug'},
}
NATIVE_TYPES = {'feature', 'task', 'bug'}


def issue_refs(text, repo):
    """Extrai referências explícitas, sem seguir links ou transportar seu conteúdo."""
    refs = set()
    for match in REF.finditer(text):
        token = match[0].lower()
        if token.startswith('https://'):
            owner, name, _, num = token.removeprefix('https://github.com/').split('/')
            full = f'{owner}/{name}'
        else:
            full, num = token.rsplit('#', 1)
        try:
            number = int(num)
        except ValueError:
            raise Unverified from None
        refs.add((full or repo.lower(), number))
    return refs


def without_code_spans(text):
    """Oculta spans com delimitadores de mesmo tamanho, inclusive multilinha.

    Um delimitador sem par continua literal; não pode esconder uma declaração.
    Dentro do span, crases de outro tamanho pertencem ao conteúdo.
    """
    runs = list(re.finditer(r'\x60+', text))
    by_size = {}
    for index, run in enumerate(runs):
        by_size.setdefault(len(run[0]), []).append(index)
    output = []
    cursor = index = 0
    while index < len(runs):
        opener = runs[index]
        start, size = opener.start(), len(opener[0])
        # Fora do código, uma barra escapa só a primeira crase da sequência.
        before = start - 1
        while before >= 0 and text[before] == '\\':
            before -= 1
        if (start - 1 - before) % 2:
            start += 1
            size -= 1
        candidates = by_size.get(size, [])
        next_run = bisect_right(candidates, index)
        if next_run == len(candidates):
            index += 1
            continue
        closer = candidates[next_run]
        output.extend((text[cursor:start], ' '))
        cursor = runs[closer].end()
        index = closer + 1
    output.append(text[cursor:])
    return ''.join(output)


def comment_line(line, raw, offset, runs_by_size, paragraph_ends, active, inline_end):
    """Lê comentários e spans na ordem do texto, sem interpretar código como HTML."""
    token = re.compile(r'<!--|-->|\x60+')
    source_tokens = list(token.finditer(raw))
    output = []
    cursor = 0
    for item, source in zip(token.finditer(line), source_tokens):
        absolute = offset + source.start()
        if active:
            if item[0] == '-->':
                cursor = item.end()
                active = False
            continue
        if absolute < inline_end:
            continue
        if item[0] == '<!--':
            output.extend((line[cursor:item.start()], ' '))
            cursor = item.end()
            active = True
        elif item[0].startswith(chr(96)):
            size = len(item[0])
            before = item.start() - 1
            while before >= 0 and line[before] == '\\':
                before -= 1
            if (item.start() - 1 - before) % 2:
                size -= 1
            candidates = runs_by_size.get(size, [])
            next_run = bisect_right(candidates, absolute)
            boundary = bisect_right(paragraph_ends, absolute)
            end = paragraph_ends[boundary] if boundary < len(paragraph_ends) else float('inf')
            if next_run < len(candidates) and candidates[next_run] < end:
                inline_end = candidates[next_run] + size
    if not active:
        output.append(line[cursor:])
    return ''.join(output), active, inline_end


def closing_refs(text, repo):
    """Extrai intenções explícitas e ignora exemplos em código e comentários."""
    # Índice de delimitadores: cada token é visitado uma vez, sem refazer sufixos.
    runs_by_size = {}
    for run in re.finditer(r'\x60+', text):
        runs_by_size.setdefault(len(run[0]), []).append(run.start())
    paragraph_ends = [m.start() for m in re.finditer(r'\n[ \t]*\n', text)]
    html_comment, inline_end, offset = False, 0, 0
    blocks = [[]]
    fence = None
    in_paragraph = False
    list_indents = [0]
    quote_depth = 0
    quote_marker = re.compile(r'^( *(?:(?:[-+*]|[0-9]{1,9}[.)]) {1,4})?)> ?')
    thematic_break = re.compile(r' {0,3}(?:(?:- *){3,}|(?:\* *){3,}|(?:_ *){3,})')
    for record in text.splitlines(keepends=True):
        raw = record.rstrip('\r\n')
        line_offset = offset
        offset += len(record)
        line = raw.expandtabs(4)
        depth = 0
        # Dentro de uma cerca, sinais > adicionais são conteúdo literal.
        while not fence or depth < quote_depth:
            quote = quote_marker.match(line)
            if not quote:
                break
            line = quote[1] + line[quote.end():]
            depth += 1
        if depth != quote_depth:
            # Sair da citação termina inclusive uma cerca não fechada.
            fence = None
            in_paragraph = False
            if blocks[-1]:
                blocks.append([])
        quote_depth = depth
        starts_block = not line.strip()
        if line.strip():
            indent = len(line) - len(line.lstrip(' '))
            # A continuação de um parágrafo pode ter menos recuo que o item da lista.
            block_marker = re.match(
                r'#{1,6}(?:\s|$)|>|\x60{3,}|~{3,}|(?:[-+*]|[0-9]{1,9}[.)])(?:\s|$)',
                line[indent:],
            )
            if (in_paragraph and indent < list_indents[-1] and not block_marker
                    and not thematic_break.fullmatch(line)):
                line = line[indent:]
            else:
                while indent < list_indents[-1]:
                    list_indents.pop()
                    fence = None
                    in_paragraph = False
                    starts_block = True
                line = line[list_indents[-1]:]
        if not fence:
            marker = re.match(r' {0,3}(?:[-+*]|[0-9]{1,9}[.)]) {1,4}(?=\S)', line)
            if marker:
                list_indents.append(list_indents[-1] + marker.end())
                line = line[marker.end():]
                starts_block = True
                in_paragraph = False
        raw_edge = re.fullmatch(r' {0,3}(\x60{3,}|~{3,})(.*)', line)
        raw_fence = raw_edge and (raw_edge[1][0] == '~' or chr(96) not in raw_edge[2])
        if (not fence and (html_comment or not raw_fence)
                and (html_comment or in_paragraph or not line.startswith('    '))):
            line, html_comment, inline_end = comment_line(
                line, raw, line_offset, runs_by_size, paragraph_ends, html_comment, inline_end)
            starts_block = starts_block or not line.strip()
        edge = re.fullmatch(r' {0,3}(\x60{3,}|~{3,})(.*)', line)
        if fence:
            if edge and edge[1][0] == fence[0] and len(edge[1]) >= len(fence) and not edge[2].strip():
                fence = None
            continue
        opens_fence = edge and (edge[1][0] == '~' or chr(96) not in edge[2])
        heading = re.match(r' {0,3}#{1,6}(?:\s|$)', line)
        separator = thematic_break.fullmatch(line)
        if (starts_block or opens_fence or heading or separator) and blocks[-1]:
            blocks.append([])
        if opens_fence:
            fence = edge[1]
            in_paragraph = False
        elif separator or not line.strip():
            in_paragraph = False
        elif in_paragraph or not line.startswith('    '):
            blocks[-1].append(line)
            in_paragraph = heading is None
            if heading:
                blocks.append([])
    result = set()
    for block in blocks:
        visible = without_code_spans('\n'.join(block))
        for match in CLOSE.finditer(visible):
            result.update(issue_refs(match[1], repo))
    return result


def inspect_pr(api, repo, number, head, base):
    """Compara o evento com a leitura do PR e repele corridas e provas parciais."""
    try:
        before = api.metadata(repo, number)
        if before['headRefOid'] != head or before['baseRefName'] != base:
            raise Unverified
        commits = api.commits(repo, number, before)
        closures = closing_refs(before.get('body') or '', repo) | set(api.closing(repo, number, before))
        commit_refs = set()
        for text in commits:
            commit_refs.update(issue_refs(text, repo))
        if len(commit_refs | closures) > 200:
            return {'status': 'UNVERIFIED', 'findings': ['REFERENCE_BUDGET_EXCEEDED']}
        findings = set()
        partial = False
        for ref in commit_refs | closures:
            try:
                kind = api.issue_type(*ref)
            except Unverified:
                partial = True
                continue
            if kind == 'Feature':
                if ref in commit_refs:
                    findings.add('FEATURE_IN_COMMIT')
                if base != 'main' and ref in closures:
                    findings.add('FEATURE_CLOSING_NON_MAIN')
        after = api.metadata(repo, number)
        if before != after:
            raise Unverified
        if partial:
            findings.add('ISSUE_TYPE_UNVERIFIED')
        status = 'UNVERIFIED' if partial else ('VIOLATION' if findings else 'PASS')
        return {'status': status, 'findings': sorted(findings)}
    except (Unverified, KeyError, TypeError, ValueError, AttributeError):
        return {'status': 'UNVERIFIED', 'findings': ['PR_CONTEXT_UNVERIFIED']}


CONNECTION = 'totalCount pageInfo { hasNextPage endCursor }'
PR_CONTEXT = 'id number headRefOid baseRefName baseRefOid body updatedAt'
PR_PAGE_CONTEXT = 'id number headRefOid baseRefName baseRefOid updatedAt'
PARAMS = '$owner:String!, $name:String!, $number:Int!'
REPO_OPEN = 'repository(owner:$owner,name:$name)'
PR_OPEN = 'pullRequest(number:$number)'


def gql(query, variables):
    """Usa a sessão autorizada do GitHub sem imprimir a resposta ou seus erros."""
    try:
        response = subprocess.run(
            ['gh', 'api', '--hostname', 'github.com', 'graphql', '--input', '-'],
            input=json.dumps({'query': query, 'variables': variables}),
            capture_output=True, text=True, check=False, timeout=60,
        )
        reply = json.loads(response.stdout)
        if response.returncode or reply.get('errors') or not isinstance(reply.get('data'), dict):
            raise Unverified
        return reply['data']
    except (OSError, ValueError, subprocess.TimeoutExpired, AttributeError):
        raise Unverified from None


def paginate(fetch, identity):
    """Uma conexão só é válida com todos os nós, total e cursores coerentes."""
    cursor, total = None, None
    seen, cursors, result = set(), set(), []
    while True:
        page = fetch(cursor)
        count, nodes, info = page['totalCount'], page['nodes'], page['pageInfo']
        if type(count) is not int or count < 0 or not isinstance(nodes, list):
            raise Unverified
        if total is not None and total != count:
            raise Unverified
        total = count
        for node in nodes:
            key = identity(node)
            if not isinstance(key, str) or not key or key in seen:
                raise Unverified
            seen.add(key)
            result.append(node)
        if not isinstance(info.get('hasNextPage'), bool):
            raise Unverified
        if not info['hasNextPage']:
            if len(result) != total:
                raise Unverified
            return result
        cursor = info.get('endCursor')
        if not nodes or not isinstance(cursor, str) or not cursor or cursor in cursors:
            raise Unverified
        cursors.add(cursor)


class Github:
    """Lê PR, commits, vínculos de fechamento e classificação das issues."""
    def __init__(self, request=gql):
        self.request = request

    def query(self, repo, number, template, cursor=None, paged=False):
        owner, name = repo.split('/')
        args = {'owner': owner, 'name': name, 'number': number}
        if paged:
            args['cursor'] = cursor
        try:
            found = self.request(template, args)['repository']
            if found['nameWithOwner'].lower() != repo.lower():
                raise Unverified
            return found
        except (TypeError, KeyError, AttributeError):
            raise Unverified from None

    def metadata(self, repo, number):
        query = f'query({PARAMS}) {{ {REPO_OPEN} {{ nameWithOwner {PR_OPEN} {{ {PR_CONTEXT} }} }} }}'
        pr = self.query(repo, number, query)['pullRequest']
        if not isinstance(pr, dict) or pr.get('number') != number or not pr.get('id'):
            raise Unverified
        return pr

    def connection(self, repo, number, before, field, selection, cursor):
        query = (
            f'query({PARAMS},$cursor:String) {{ {REPO_OPEN} {{ nameWithOwner '
            f'{PR_OPEN} {{ {PR_PAGE_CONTEXT} {field}(first:100,after:$cursor) '
            f'{{ {CONNECTION} nodes {{ {selection} }} }} }} }} }}'
        )
        pr = self.query(repo, number, query, cursor, True)['pullRequest']
        if not isinstance(pr, dict) or any(pr.get(key) != before[key] for key in PR_PAGE_CONTEXT.split()):
            raise Unverified
        return pr[field]

    def commits(self, repo, number, before):
        nodes = paginate(
            lambda cursor: self.connection(repo, number, before, 'commits', 'commit { oid message }', cursor),
            lambda node: node['commit']['oid'],
        )
        if not nodes or nodes[-1]['commit']['oid'] != before['headRefOid']:
            raise Unverified
        result = [node['commit']['message'] for node in nodes]
        if not all(isinstance(message, str) for message in result):
            raise Unverified
        return result

    def closing(self, repo, number, before):
        nodes = paginate(
            lambda cursor: self.connection(
                repo, number, before, 'closingIssuesReferences', 'id number repository { nameWithOwner }', cursor,
            ),
            lambda node: node['id'],
        )
        result = []
        for node in nodes:
            name, n = node['repository']['nameWithOwner'], node['number']
            if not isinstance(name, str) or not re.fullmatch(REPO, name) or type(n) is not int or n < 1:
                raise Unverified
            result.append((name.lower(), n))
        return result

    def issue_type(self, repo, number):
        """Classifica nativamente ou por labels legados explícitos, nunca pelo título."""
        query = (
            f'query({PARAMS},$cursor:String) {{ {REPO_OPEN} {{ nameWithOwner '
            'issueOrPullRequest(number:$number) { __typename '
            '... on PullRequest { id number } ... on Issue { id number issueType { name } '
            f'labels(first:100,after:$cursor) {{ {CONNECTION} nodes {{ id name }} }} }} }} }} }}'
        )
        header = None

        def fetch(cursor):
            nonlocal header
            issue = self.query(repo, number, query, cursor, True)['issueOrPullRequest']
            if not isinstance(issue, dict) or issue.get('number') != number or not issue.get('id'):
                raise Unverified
            native = (issue.get('issueType') or {}).get('name') if 'issueType' in issue else None
            meta = issue['id'], issue.get('__typename'), native
            if header is not None and header != meta:
                raise Unverified
            header = meta
            if issue.get('__typename') == 'PullRequest':
                return {'totalCount': 0, 'nodes': [], 'pageInfo': {'hasNextPage': False}}
            if issue.get('__typename') != 'Issue' or 'issueType' not in issue:
                raise Unverified
            return issue['labels']

        try:
            labels = paginate(fetch, lambda node: node['id'])
            if header[1] == 'PullRequest':
                return 'PullRequest'
            names = {label['name'].casefold() for label in labels}
            native = header[2].casefold() if header[2] else None
            if native == 'feature' or names & LEGACY_FEATURE:
                return 'Feature'
            if native in NATIVE_TYPES:
                return native.title()
            if native is None:
                matching = [kind for kind, expected in LEGACY_NON_FEATURE.items() if names & expected]
                if len(matching) == 1:
                    return matching[0]
            raise Unverified
        except (KeyError, TypeError, AttributeError, ValueError):
            raise Unverified from None


def main():
    """Extrai somente campos de identidade do evento local da Action."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--event', type=Path, default=os.environ.get('GITHUB_EVENT_PATH'))
    args = parser.parse_args()
    try:
        event = json.loads(args.event.read_text(encoding='utf-8'))
        repo, number, pr = event['repository']['full_name'], event['number'], event['pull_request']
        head, base = pr['head']['sha'], pr['base']['ref']
        if (not re.fullmatch(REPO, repo) or type(number) is not int or number < 1
                or number != pr['number'] or pr['base']['repo']['full_name'].lower() != repo.lower()
                or not re.fullmatch(r'[0-9a-f]{40}', head) or not isinstance(base, str) or not base):
            raise Unverified
        result = inspect_pr(Github(), repo.lower(), number, head, base)
    except (Unverified, OSError, KeyError, TypeError, ValueError, AttributeError):
        result = {'status': 'UNVERIFIED', 'findings': ['PR_CONTEXT_UNVERIFIED']}
    print(json.dumps(result, ensure_ascii=False))
    return {'PASS': 0, 'VIOLATION': 1, 'UNVERIFIED': 2}[result['status']]


if __name__ == '__main__':
    raise SystemExit(main())

