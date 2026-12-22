
import unittest

from governance.validate_pr_topology import inspect_pr, issue_refs, closing_refs, Unverified

REPO = 'octocat/project'
HEAD = 'a' * 40
PR = {'headRefOid': HEAD, 'baseRefName': 'main', 'baseRefOid': 'c' * 40, 'updatedAt': 'now', 'body': 'Closes #9'}


class FakeAPI:
    def __init__(self):
        self.pr = PR.copy()
        self.messages = ['Implementação de #2']
        self.types = {(REPO, 2): 'Task', (REPO, 9): 'Feature'}
        self.linked = [(REPO, 9)]
        self.race = False
        self.metadata_calls = 0

    def metadata(self, *_):
        self.metadata_calls += 1
        if self.race and self.metadata_calls > 1:
            return dict(self.pr, body='Closes #123')
        return self.pr

    def commits(self, *_):
        return self.messages

    def closing(self, *_):
        return self.linked

    def issue_type(self, repo, number):
        if (repo, number) not in self.types:
            raise Unverified
        return self.types[(repo, number)]


class TopologyTest(unittest.TestCase):
    def validate(self, fake, base='main'):
        return inspect_pr(fake, REPO, 7, HEAD, base)

    def test_task_commit_and_feature_close_on_main(self):
        self.assertEqual(self.validate(FakeAPI())['status'], 'PASS')

    def test_feature_in_commit_body_blocks_even_on_main(self):
        fake = FakeAPI()
        fake.messages = ['Assunto de #2\n\nRefs: #9']
        self.assertIn('FEATURE_IN_COMMIT', self.validate(fake)['findings'])

    def test_non_main_explicit_feature_close_is_detected_without_graphql_links(self):
        fake = FakeAPI()
        fake.pr['baseRefName'] = 'feat/work'
        fake.linked = []
        self.assertIn('FEATURE_CLOSING_NON_MAIN', self.validate(fake, 'feat/work')['findings'])

    def test_quoted_fences_ignore_examples_and_keep_following_closures(self):
        for fence in (chr(96) * 3, '~~~'):
            for prefix, continuation in (('> ', '> '), ('> > ', '> > '),
                                         ('- > ', '  > '), ('> - ', '>   ')):
                with self.subTest(fence=fence, prefix=prefix):
                    quoted = f'{prefix}{fence}text\n{continuation}Closes #9\n{continuation}{fence}'
                    self.assertEqual(closing_refs(quoted, REPO), set())
                    self.assertEqual(closing_refs(quoted + '\n\nCloses #2', REPO), {(REPO, 2)})
                    unclosed = f'{prefix}{fence}text\n{continuation}Closes #9\n\nCloses #2'
                    self.assertEqual(closing_refs(unclosed, REPO), {(REPO, 2)})
            quoted = f'> {fence}text\n> > {fence}\n> Closes #9\n> {fence}'
            self.assertEqual(closing_refs(quoted, REPO), set())
            self.assertEqual(closing_refs(quoted + '\nCloses #2', REPO), {(REPO, 2)})

    def test_inline_code_uses_equal_delimiter_runs_and_spans_lines(self):
        for body in (
            '``example ` Closes #9``',
            '`example\nCloses #9\nend`',
            '``example\n` Closes #9\nend``',
            '``Closes #9` still code``',
        ):
            with self.subTest(body=body):
                self.assertEqual(closing_refs(body, REPO), set())
                self.assertEqual(closing_refs(body + ' Closes #2', REPO), {(REPO, 2)})

    def test_unmatched_inline_delimiter_does_not_hide_real_directive(self):
        for body in ('`Closes #9', '``Closes #9`', '``example ` Closes #9',
                     '`example\nCloses #9', '`example\n\nCloses #9\nend`'):
            with self.subTest(body=body):
                self.assertEqual(closing_refs(body, REPO), {(REPO, 9)})

    def test_escaped_inline_opener_stays_literal(self):
        self.assertEqual(closing_refs(r'\`Closes #9`', REPO), {(REPO, 9)})
        self.assertEqual(closing_refs(r'\``Closes #9`', REPO), set())
        self.assertEqual(closing_refs(r'`Closes #9\` Closes #2', REPO), {(REPO, 2)})

    def test_comment_openers_in_code_never_remove_following_directive(self):
        for fence in (chr(96) * 3, '~~~'):
            for prefix, continuation in (('', ''), ('> ', '> '), ('- ', '  '),
                                         ('> - ', '>   '), ('- > ', '  > ')):
                with self.subTest(fence=fence, prefix=prefix):
                    body = f'{prefix}{fence}html\n{continuation}<!--\n{continuation}{fence}\n\nCloses #9'
                    self.assertEqual(closing_refs(body, REPO), {(REPO, 9)})
        for body in ('`<!--` Closes #9', '``example ` <!--`` Closes #9',
                     '`example\nliteral <!-- marker\nend` Closes #9'):
            with self.subTest(body=body):
                self.assertEqual(closing_refs(body, REPO), {(REPO, 9)})

    def test_real_comments_hide_fence_examples_and_span_blank_blocks(self):
        for prefix, continuation in (('', ''), ('> ', '> '), ('- ', '  ')):
            body = (f'{prefix}<!--\n{continuation}```html\n{continuation}Closes #8\n'
                    f'{continuation}\n{continuation}~~~\n{continuation}Closes #7\n'
                    f'{continuation}-->\n\nCloses #9')
            with self.subTest(prefix=prefix):
                self.assertEqual(closing_refs(body, REPO), {(REPO, 9)})
        self.assertEqual(closing_refs('Intro <!--\n\nCloses #8\n--> Closes #9', REPO), {(REPO, 8), (REPO, 9)})
        self.assertEqual(closing_refs('<!-- ` Closes #8 --> Closes #9', REPO), {(REPO, 9)})
        self.assertEqual(closing_refs('<!-- Closes #8', REPO), set())
        self.assertEqual(closing_refs('<!-- ` -->\n<!--\nCloses #8\n` -->\nCloses #9', REPO), {(REPO, 9)})
        self.assertEqual(closing_refs('    <!--\n\nCloses #9', REPO), {(REPO, 9)})

    def test_many_comment_and_code_tokens_preserve_real_directive(self):
        body = ('<!-- ` -->\n`<!--` text\n' * 1000) + '\nCloses #9'
        self.assertEqual(closing_refs(body, REPO), {(REPO, 9)})

    def test_html_example_cannot_make_non_main_feature_close_pass(self):
        fake = FakeAPI()
        fake.pr.update(baseRefName='feat/work', body='```html\n<!--\n```\n\nCloses #9')
        fake.linked = []
        self.assertEqual(self.validate(fake, 'feat/work')['findings'], ['FEATURE_CLOSING_NON_MAIN'])

    def test_commonmark_html_block_interrupts_unmatched_inline_code(self):
        # Conferido no renderizador oficial GitHub: só `example fica visível.
        body = '`example\n<!--\nend` Closes #9'
        self.assertEqual(closing_refs(body, REPO), set())

    def test_commonmark_container_exit_starts_a_separate_fence(self):
        for prefix in ('> ', '- '):
            # Sem continuação do contêiner, a cerca abaixo está fora dele.
            body = f'{prefix}<!--\n```html\nCloses #8\n\n~~~\nCloses #7\n-->\nCloses #9'
            with self.subTest(prefix=prefix):
                self.assertEqual(closing_refs(body, REPO), set())

    def test_heading_boundary_cannot_expose_a_commented_directive(self):
        for separator in ('## Details', '---', '- Separate item', '> Quote'):
            body = f'`unmatched\n{separator}\n<!-- Closes #9 -->\n`'
            with self.subTest(separator=separator):
                self.assertEqual(closing_refs(body, REPO), set())
        fake = FakeAPI()
        fake.pr.update(baseRefName='feat/work', body='`unmatched\n## Details\n<!-- Closes #9 -->\n`')
        fake.linked = []
        self.assertEqual(self.validate(fake, 'feat/work')['status'], 'PASS')

    def test_github_rendered_synthetic_examples(self):
        import json
        from pathlib import Path
        path = Path(__file__).resolve().parent / 'fixtures/pr-topology-github-markdown.json'
        for case in json.loads(path.read_text())['cases']:
            with self.subTest(name=case['name']):
                self.assertEqual(closing_refs(case['body'], REPO),
                                 {(REPO, n) for n in case['numbers']})

    def test_visible_html_blocks_keep_closing_directives(self):
        for body in ('<div>\nCloses #9\n</div>', '<p>Closes #9</p>',
                     '<ul><li>Closes #9</li></ul>', '<div><p><b>Closes</b> #9</p></div>'):
            with self.subTest(body=body):
                self.assertEqual(closing_refs(body, REPO), {(REPO, 9)})
        fake = FakeAPI()
        fake.pr.update(baseRefName='feat/work', body='<div>\nCloses #9\n</div>')
        fake.linked = []
        self.assertEqual(self.validate(fake, 'feat/work')['findings'], ['FEATURE_CLOSING_NON_MAIN'])

    def test_html_comments_and_example_tags_do_not_provide_closures(self):
        for tag in ('pre', 'code', 'script', 'style'):
            for body in (f'<div><{tag}>Closes #8</{tag}><p>Closes #9</p></div>',
                         f'<{tag}>Closes #8</{tag}>\n\nCloses #9',
                         f'Intro <{tag}>Closes #8</{tag}> Closes #9'):
                with self.subTest(tag=tag, body=body):
                    self.assertEqual(closing_refs(body, REPO), {(REPO, 9)})
        self.assertEqual(closing_refs('<div><!-- Closes #8 --><p>Closes #9</p></div>', REPO), {(REPO, 9)})
        self.assertEqual(closing_refs('<div><code>\n\nCloses #8\n\n</code><p>Closes #9</p></div>', REPO), {(REPO, 9)})

    def test_distinct_html_blocks_never_assemble_a_directive(self):
        for body in ('<div>Closes</div><div>#9</div>', '<p>Closes</p><p>#9</p>',
                     '<ul><li>Closes</li><li>#9</li></ul>', '<div>Closes</div>\n\n#9'):
            with self.subTest(body=body):
                self.assertEqual(closing_refs(body, REPO), set())

    def test_top_level_indented_code_is_not_a_closure(self):
        fake = FakeAPI()
        fake.pr.update(baseRefName='feat/work', body='Exemplo:\n\n    Closes #9')
        fake.linked = []
        self.assertEqual(self.validate(fake, 'feat/work')['status'], 'PASS')

    def test_shorter_fence_does_not_hide_a_closure_after_the_block(self):
        fence = chr(96)
        body = f'{fence * 4}\n{fence * 3}txt\nExemplo\n{fence * 4}\nCloses #9'
        fake = FakeAPI()
        fake.pr.update(baseRefName='feat/work', body=body)
        fake.linked = []
        result = self.validate(fake, 'feat/work')
        self.assertEqual(result['findings'], ['FEATURE_CLOSING_NON_MAIN'])

    def test_indented_paragraph_continuation_is_not_a_code_block(self):
        self.assertEqual(closing_refs('Entrega\n    Closes #9', REPO), {(REPO, 9)})

    def test_indented_list_paragraph_keeps_the_closure(self):
        fake = FakeAPI()
        fake.pr.update(baseRefName='feat/work', body='- Item\n\n    Closes #9')
        fake.linked = []
        result = self.validate(fake, 'feat/work')
        self.assertEqual(result['findings'], ['FEATURE_CLOSING_NON_MAIN'])

    def test_indented_code_in_a_list_or_after_a_heading_is_ignored(self):
        for body in ('- Item\n\n      Closes #9', '## Exemplo\n    Closes #9'):
            with self.subTest(body=body):
                self.assertEqual(closing_refs(body, REPO), set())

    def test_nested_list_uses_its_own_content_indentation(self):
        prefix = '- Externo\n  - Interno\n\n'
        self.assertEqual(closing_refs(prefix + '      Closes #9', REPO), {(REPO, 9)})
        self.assertEqual(closing_refs(prefix + '        Closes #9', REPO), set())

    def test_fence_can_open_at_the_start_of_a_list_item(self):
        fence = chr(96) * 3
        body = f'- {fence}txt\n  Closes #9\n  {fence}'
        self.assertEqual(closing_refs(body, REPO), set())
        self.assertEqual(closing_refs(body + '\n\n  Closes #9', REPO), {(REPO, 9)})

    def test_closing_directive_cannot_cross_between_blocks(self):
        for body in ('- Closes\n- #9', 'Closes\n- #9', 'Closes\n\n#9'):
            with self.subTest(body=body):
                self.assertEqual(closing_refs(body, REPO), set())
        for indent in ('', ' ', '  '):
            with self.subTest(indent=indent):
                self.assertEqual(closing_refs(f'- Closes\n{indent}#9', REPO), {(REPO, 9)})

    def test_thematic_break_ends_the_list_before_indented_code(self):
        for separator in ('---', '***', '_ _ _'):
            with self.subTest(separator=separator):
                prefix = f'- Item\n{separator}\n\n'
                self.assertEqual(closing_refs(prefix + '    Closes #9', REPO), set())
                self.assertEqual(closing_refs(prefix + 'Closes #9', REPO), {(REPO, 9)})

    def test_non_main_canonical_link_is_detected_even_without_body_keyword(self):
        fake = FakeAPI()
        fake.pr.update(baseRefName='feat/work', body='Refs #9')
        self.assertEqual(self.validate(fake, 'feat/work')['status'], 'VIOLATION')

    def test_non_closing_feature_pr_body_reference_is_allowed(self):
        fake = FakeAPI()
        fake.pr.update(baseRefName='feat/work', body='Refs #9')
        fake.linked = []
        self.assertEqual(self.validate(fake, 'feat/work')['status'], 'PASS')

    def test_partial_api_and_commit_race_are_unverified(self):
        fake = FakeAPI()
        fake.race = True
        self.assertEqual(self.validate(fake)['status'], 'UNVERIFIED')
        fake = FakeAPI()
        fake.messages = ['Refs #999']
        self.assertEqual(self.validate(fake)['status'], 'UNVERIFIED')

    def test_pr_reference_not_treated_as_issue(self):
        fake = FakeAPI()
        fake.messages = ['Checa #8 e https://github.com/octocat/project/pull/8']
        fake.types[(REPO, 8)] = 'PullRequest'
        self.assertEqual(self.validate(fake)['status'], 'PASS')

    def test_explicit_reference_lexing(self):
        self.assertEqual(issue_refs('refs (#2) other/repo#3 https://github.com/owner/foo/issues/4', REPO),
                         {(REPO, 2), ('other/repo', 3), ('owner/foo', 4)})
        self.assertEqual(closing_refs('Refs #7\nFIXES: #2, other/repo#3 and #4\n\x60Fixes #6\x60', REPO),
                         {(REPO, 2), ('other/repo', 3), (REPO, 4)})


class GatewayTest(unittest.TestCase):
    def test_commit_pages_and_exact_final_sha(self):
        from governance.validate_pr_topology import Github
        first = 'b' * 40
        before = dict(PR, id='PR_1', number=7)
        calls = []
        def request(query, args):
            calls.append(args.get('cursor'))
            last = args['cursor'] is not None
            node = {'commit': {'oid': HEAD if last else first, 'message': 'Refs #2'}}
            page = {'totalCount': 2, 'nodes': [node],
                    'pageInfo': {'hasNextPage': not last, 'endCursor': 'cursor'}}
            return {'repository': {'nameWithOwner': REPO, 'pullRequest': dict(before, commits=page)}}
        self.assertEqual(Github(request).commits(REPO, 7, before), ['Refs #2', 'Refs #2'])
        self.assertEqual(calls, [None, 'cursor'])
        with self.assertRaises(Unverified):
            Github(request).commits(REPO, 7, dict(before, headRefOid=first))

    def test_issue_legacy_label_and_missing_native_data(self):
        from governance.validate_pr_topology import Github
        data = {'__typename': 'Issue', 'id': 'Issue_9', 'number': 9, 'issueType': None,
                'labels': {'totalCount': 1, 'nodes': [{'id': 'L1', 'name': 'nivel:feature'}],
                           'pageInfo': {'hasNextPage': False, 'endCursor': None}}}
        def request(_, args):
            return {'repository': {'nameWithOwner': REPO, 'issueOrPullRequest': data}}
        self.assertEqual(Github(request).issue_type(REPO, 9), 'Feature')
        data['labels']['nodes'][0]['name'] = 'unrelated'
        with self.assertRaises(Unverified):
            Github(request).issue_type(REPO, 9)
        data['labels']['nodes'][0]['name'] = 'level:task'
        self.assertEqual(Github(request).issue_type(REPO, 9), 'Task')
        data['labels']['nodes'][0]['name'] = 'type:bug'
        self.assertEqual(Github(request).issue_type(REPO, 9), 'Bug')
        data['labels']['nodes'][0]['name'] = 'type:feature'
        data['issueType'] = {'name': 'Task'}
        self.assertEqual(Github(request).issue_type(REPO, 9), 'Feature')
        data['issueType'] = {'name': 'Feature'}
        data['labels']['totalCount'] = 2
        with self.assertRaises(Unverified):
            Github(request).issue_type(REPO, 9)

    def test_parser_dependencies_are_fixed_and_installed_without_pr_checkout(self):
        from pathlib import Path
        import textwrap
        root = Path(__file__).resolve().parents[1]
        requirements = (root / 'governance/requirements-pr-topology.txt').read_text()
        workflow = (root / '.github/workflows/pr-topology.yml').read_text()
        embedded = workflow.split("<<'REQUIREMENTS'\n", 1)[1].split('\n          REQUIREMENTS', 1)[0]
        self.assertEqual(textwrap.dedent(embedded).strip(), requirements.strip())
        for line in requirements.splitlines():
            if line and not line.startswith('#'):
                self.assertRegex(line, r'^[a-z-]+==[0-9.]+ --hash=sha256:[0-9a-f]{64}$')
        self.assertIn('--require-hashes', workflow)
        tests = (root / '.github/workflows/test-pr-topology.yml').read_text()
        self.assertIn("'governance/requirements-pr-topology.txt'", tests)
        self.assertIn('--require-hashes -r governance/requirements-pr-topology.txt', tests)

    def test_workflow_embeds_same_source_and_does_not_check_out_head(self):
        from pathlib import Path
        import textwrap
        root = Path(__file__).resolve().parents[1]
        workflow = (root / '.github/workflows/pr-topology.yml').read_text()
        embedded = workflow.split("<<'PY'\n", 1)[1].split('\n          PY\n', 1)[0]
        self.assertEqual(textwrap.dedent(embedded).strip(),
                         (root / 'governance/validate_pr_topology.py').read_text().strip())
        self.assertNotIn('uses:', workflow)
        self.assertNotIn('secrets.', workflow)

