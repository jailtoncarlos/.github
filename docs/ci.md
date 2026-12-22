# CI reutilizável de PR: piloto v1

O objetivo é tornar o resultado de CI previsível sem substituir os ganchos e
testes que cada projeto já mantém. O workflow recebe apenas um perfil conhecido.
O job incondicional de resultado inclui todos os passos necessários do perfil.
Perfis desconhecidos ou vazios, pré-requisitos ausentes e comandos com erro
reprovam o job; falha, cancelamento ou falta de execução não são aprovação.

| Perfil | Comando do projeto | Pré-requisito |
| --- | --- | --- |
| public-data | sh scripts/check-dev.sh | O script tem de existir; requirements-dev.txt é instalado quando presente. |
| sia | uv sync --frozen --group dev; uvx --python 3.12 pre-commit@4.2.0 run --all-files --show-diff-on-failure | uv.lock e .pre-commit-config.yaml presentes; ganchos seguem o lock com UV_FROZEN=1. |

O workflow só aceita o evento pull_request; não use pull_request_target.
Executa sobre o commit HEAD informado no evento, não sobre a integração
sintética com a base. Ele verifica o SHA efetivamente recuperado e o registra
no job. Mantenha as verificações de integração já existentes no consumidor.
Não use segredos, credenciais persistentes, dados reais ou deploy neste
workflow. Aprovações do GitHub para PRs de forks continuam aplicáveis.

## Adoção e rollback

1. Copie [o exemplo](../examples/ci-pr.yml) para .github/workflows/ci-padrao.yml
   no consumidor. Fixe o SHA completo revisado do workflow e configure o perfil.
2. Abra um PR piloto sem modificar os workflows existentes nem a proteção da
   branch. Não filtre eventos por caminho: todo novo commit deve ter resultado.
3. No PR piloto, registre os resultados dos casos: HEAD com sucesso; mudança de
   teste que falha; push da correção com novo HEAD e sucesso. Confira o nome
   exato emitido pela API de checks: o nome esperado do exemplo é CI / resultado.
   Confira o SHA no log do job. Teste sem alterar a main.
4. Só proponha tornar o nome observado obrigatório após o piloto e revisão.
   GitHub e política do projeto devem exigir esse resultado atual; a revisão
   de código, CA/DoD e apreciação das threads continuam separadas.
5. Atualize o SHA por PR. Para reverter no piloto, reverta o chamador ou volte
   ao SHA anterior aprovado. Após eventual ativação como check obrigatório,
   coordene qualquer remoção ou renomeação com a regra da branch.

Não há módulos separados para documentação, Docker, Node, Java ou E2E nesta
versão. O piloto roda a verificação nativa do perfil inclusive em PR de docs;
não promete uma validação de Markdown que o repositório ainda não tenha.

## Verificação do contrato central

A partir da raiz, execute com Python 3 e PyYAML instalados:

    python3 -m unittest discover -s tests -v
    actionlint .github/workflows/ci-pr.yml examples/ci-pr.yml

O teste executa os passos reais de validação local para os casos de perfil
conhecido, inválido ou vazio e de script ausente, com sucesso ou com falha.
A execução no GitHub Actions, a entrada pull_request e o nome real do check
são comprovados nos pilotos, não pelo linter.
