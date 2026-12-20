# Referências a Feature em commits e PRs

Esta verificação informativa não aprova, fecha ou faz merge de nada. Uma Feature
é planejada em subissues executáveis. Em mensagens de commit (título e corpo),
referencie as subissues corretas; nunca referencie a Feature, mesmo com `Refs`.
Em um PR, `Refs #...` pode mencionar a Feature. A intenção de fechar a Feature
só é permitida quando o alvo é exatamente `main`. Isso não comprova aceite,
subissues fechadas, revisão ou qualquer outro critério de merge.

O validador reconhece o tipo nativo Feature e as labels existentes
`level:feature`, `nivel:feature` e `type:feature`; sinal explícito de Feature
prevalece. Na ausência de tipo nativo, labels inequívocas das mesmas famílias
podem distinguir Task ou Bug para este diagnóstico, sem comprovar sua migração
para tipo nativo. Não infere categorias pelo título. Verifica
referências explícitas locais, entre repositórios e links de issues no GitHub.
Remover a referência não concede dispensa para uma implementação que continua
sujeita às regras de rastreabilidade do repositório.

A API lê os commits e vínculos de fechamento completos, conferindo head, base
e identidade do PR antes, durante a paginação e depois. O corpo também é lido
por intenção explícita em branches em que os vínculos automáticos do GitHub
podem não existir. Se um repositório remoto não der acesso ao token padrão, se
o tipo não puder ser confirmado ou se a paginação mudar, o diagnóstico fica
**não verificado**. Mais de 200 referências distintas também ficam não
verificadas, para controlar a quantidade de consultas; nenhuma é silenciosamente
omitida de um resultado conforme. O resumo contém somente códigos internos.

## Chamar desde um repositório

Fixe a referência de `jailtoncarlos/.github` a um SHA completo verificado.
Não habilite este piloto como check obrigatório.

```yaml
on:
  pull_request_target:
    types: [opened, reopened, synchronize, edited, ready_for_review]

permissions:
  contents: read
  issues: read
  pull-requests: read

jobs:
  topology:
    uses: jailtoncarlos/.github/.github/workflows/pr-topology.yml@SHA_COMPLETO
```

Prefira `pull_request_target` para que o workflow estático venha da branch
padrão e também possa emitir o diagnóstico em PRs externos. Não adicione
checkout, execução de código do PR ou credenciais adicionais ao workflow.
`pull_request` também é aceito pelo reusable, sujeito à disponibilidade desse
evento e das permissões do token de leitura.

O workflow inclui uma cópia literal da fonte Python canônica para não fazer
checkout de uma referência variável nem depender de um SHA auto-referente.
O teste de paridade exige que as duas cópias permaneçam iguais.

```sh
python3 -B -m unittest discover -s tests -p test_validate_pr_topology.py -v
```

Referências: [vínculos e palavras de fechamento](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)
e [objeto PullRequest na API GraphQL](https://docs.github.com/en/graphql/reference/pulls#pullrequest).

