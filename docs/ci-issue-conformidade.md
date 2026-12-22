# Piloto: CI informativo de conformidade de issues

Este workflow é separado do CI técnico e do gate de PR. Não escreve em issues,
não corrige formulários, não muda ordem, não abre/reabre issues, não comenta e
não é configurado como condição de merge. Usa somente o token de execução do
repo chamador com issues: read; não há checkout, app privada, secrets herdados
ou upload de logs.

## Contrato

O chamador fica em cada repositório consumindo o workflow reutilizável por SHA
completo. Escute issues opened/edited/typed/untyped; se necessário, também
labeled/unlabeled para rótulos legados. Use workflow_dispatch e uma agenda
semanal para rechecks que não geram evento próprio. Ações de reordenação e
mudanças de vínculos precisam ser confirmadas na varredura ou execução manual
quando se desconhece se o GitHub emitirá um evento de issue para a mudança.

Para cada evento de issue, passe mode: issue e issue-number positivo. Nos
demais, passe mode: scan e max-issues (padrão 100, válido de 1 a 500). A
validação por evento/mudança de tipo e o nome visível do job exigem execução real.
Para a entrada manual de um fluxo novo, primeiro verifique se o GitHub exige a
presença desse workflow na branch padrão; não retire a proteção para testar.
A agenda roda a partir da branch padrão e pode sofrer atrasos do GitHub.

A varredura lê issues abertas ordenadas por atualização. A API pode incluir
PRs; são excluídos, mas contam no orçamento. Atingir o limite sem esgotar a
lista significa cobertura incompleta. O job também limita solicitação e tempo.
Backlog e questões legadas sem estrutura de governança ou marcador v1 ficam
fora da auditoria de formulário. Tasks continuam no recorte para verificar
se são subissues nativas.

## Regras verificadas

- Tipo nativo Feature, Task ou Bug, com fallback em rótulos dos mesmos tipos
  (nivel:, level:, type: e rótulo sem prefixo) só para continuar a avaliação.
  Sem tipo nativo confirmado a issue fica NÃO VERIFICADA, ainda que o rótulo
  permita verificar outras partes. Conflito entre fontes gera achado.
- Presença dos títulos de CA e DoD, sem ler estado ou julgar evidência de
  checkbox. Não implementa a fachada checklist-gate de MLW.
- Relações no corpo: Parent, Blocked by e Relates to, uma declaração por linha.
  Aceita #N, owner/repo#N ou URL GitHub de issue. O formato #N é relativo ao
  repositório do corpo. Relates to não é dependência e deixa essa parte NÃO
  VERIFICADA por falta de adaptador nativo confiável. Toda Task precisa ser
  subissue nativa de outra issue. Não é preciso repetir um Parent válido no
  corpo; quando o corpo ou a metadata declara um pai, ele deve coincidir com
  o vínculo nativo. A ausência comprovada gera divergência; falha da API
  deixa o vínculo não verificado. A verificação do Parent também alcança
  Tasks sem formulário e em backlog, inclusive as identificadas por rótulo
  legado, sem presumir que seu tipo nativo já foi migrado.
  Formulários são reconhecidos pelo par de títulos característico, além da
  seção de relações/plano ou metadata v1; CA/DoD isoladamente não caracterizam formulário.
- A Feature usa Etapa | Subissue | Blocked by | Entrega. O job compara o conjunto,
  duplicatas, ordem e arestas no primeiro nível. Reordenar dentro da etapa é
  válido. Aresta interna deve apontar a etapa anterior; ciclo interno é notado.
  Não infere bloqueios por ordem, nem insere o bloqueador externo como subissue.
  O significado da ordem retornada pela API deve ser comprovado com casos em
  que duas filhas são reordenadas no piloto.
- Metadata HTML governanca:v1 é opcional. Ausência é anotada, campos fornecidos
  são corroborados, mas não decidem tipo ou vínculo. O piloto observa o corpo
  efetivamente salvo; Issue Forms não garantem gravar Markdown invisível.

## Leitura incompleta não é ausência

Só o 404 específico com a mensagem "No parent issue found" prova que não há
pai. 404 genérico, 403, timeout, redirecionamento ou divergência entre o total
declarado pela API e as páginas recebidas geram NÃO VERIFICADO. Privados externos
podem estar invisíveis ao token da Actions; nenhum acesso adicional é concedido.
Tanto a relação observada quanto a legibilidade de referências explícitas entre
repos precisam ser confirmadas. O resumo não recebe corpos, segredos, URLs
ou nomes/IDs de referências inter-repositórios; confira a issue de origem.

A saída é 0 para execução íntegra sem divergências (que pode conter FORA DO
RECORTE), 1 para divergência e 2 para cobertura incompleta/não verificado. O
workflow é informativo porque não é obrigatório, não porque mascara falhas.

## Testes

    python3 -m unittest discover -s tests -p test_issue_conformidade.py -v
    actionlint .github/workflows/issue-conformidade.yml

Os testes extraem o script real do YAML. No GitHub, inclua issue válida,
divergência de Parent, etapa invertida, paralelismo, inversão/inclusão de
bloqueio, privado externo inacessível, legado e disparos ao editar corpo/tipo.
Registre as execuções no consumidor, mantendo os checks existentes.

Fontes: [eventos de Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issues) · [subissues](https://docs.github.com/en/rest/issues/sub-issues) · [dependências](https://docs.github.com/en/rest/issues/issue-dependencies) · [token automático](https://docs.github.com/en/actions/security-for-github-actions/security-guides/automatic-token-authentication) · [Issue Forms](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms).
