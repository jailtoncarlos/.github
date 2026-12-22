# Contrato do check de governança de PR

**Estado:** contrato aprovado para implementação e piloto. Este documento não
ativa o check nem modifica a proteção da branch.

## Escopo e fronteira

Um check de **Governança / CA e DoD** é separado do **CI / resultado**.
O CI técnico continua usando as suítes locais. A governança confere vínculos,
checkboxes e presença de evidência indicada. Não avalia a suficiência da
evidência, não aprova, não altera caixas, não fecha issues e não faz merge.
Revisão do código, resolução das threads e aceite final continuam separados.

**Arquitetura:** YAML reutilizável no repositório central, política no consumidor
e leitura/parsing pela capacidade canônica, fixada por SHA. Não criar um segundo
parser de Markdown nem uma cópia da regra de caixas. Não publicar dados dos
consumidores, secrets ou logs privados neste repositório. O gate pode começar em
modo piloto, sem check obrigatório ou escrita em issues/PRs.

## Entrada e decisão

- Leia o corpo, base real, branch padrão, HEAD do PR, vínculos reconhecidos e a
  configuração do consumidor. Qualifique referências como `dono/repo#número`
  para não confundir números iguais de repositórios diferentes.
- Na seção de fechamento, uma declaração formal por issue; reconheça também
  os sinônimos nativos de fechamento, para não deixar um vínculo real
  escapar da conferência. Não interprete exemplos em cercas ou comentários
  como declarações. Use a lista de issues que o GitHub pode fechar, inclusive
  as vinculadas manualmente. Pagine a conexão `closingIssuesReferences`;
  se houver erro, resposta parcial ou sem acesso, marque **não verificado**.
- Em PR para a branch padrão, compare declarações com vínculos reconhecidos.
  Sempre confira todas as issues que de fato podem ser fechadas. Uma
  declaração sem vínculo nativo ou um fechamento não declarado precisa ser
  reconciliado antes do verde. Não use mensagens de commit como atalho ao
  contrato do corpo; ao detectar uma intenção de fechamento fora dele,
  aponte a divergência. O GitHub documenta até dez vínculos por PR; paginação
  não é forma de ultrapassar a regra de vínculo.
- Para branches de Feature, use `Refs` e evidência de entrega por CA/DoD.
  Não exija vínculo de fechamento automático onde o GitHub não o reconhece.
- Em `Closes`, todos os CA/DoD pré-merge da issue precisam estar marcados e
  ter evidência. Em `Refs`, só confira os itens que o PR declara entregar.
  Confira os checkboxes aplicáveis do corpo do PR nos dois casos. Uma
  indicação justificada de não aplicabilidade não equivale a uma aprovação
  silenciosa.
- Para Feature → branch padrão, confira a Feature e **todas** as suas
  subissues de nível Task exigíveis antes do merge, via hierarquia nativa
  paginada. Não substitua isso por uma lista de `Closes` de tasks. Feche pelo
  PR apenas a Feature elegível; em caso de conferência posterior, use `Refs`.
- Itens realmente pós-merge ficam abertos e ganham registro de item,
  motivo, responsável e evidência esperada. Não trate regressão, revisão,
  teste ou evidência disponível antes do merge como pós-merge.

## Saída e vigência

Distinga **conforme**, **pendente** (detalhe por PR/issue/item) e
**não verificado** (falha de leitura, escopo parcial ou resultado desatualizado).
Somente conforme no snapshot atual pode contar como verde no rito de merge.
Vincule o resultado ao HEAD, base e ao conteúdo relevante do PR e das issues
incluindo vínculos e estado das sub-tasks. Atualize após edição do PR,
push ou alteração relevante nas issues. O evento `pull_request` sozinho não
cobre edição de issue: a implantação precisa demonstrar o reprocessamento
ou invalidação desses resultados e a reconferência imediatamente antes do merge.
Um resultado em cache para o mesmo SHA não é suficiente.

## Critérios para o piloto

Começar nos dois consumidores acordados, sem substituir checks existentes,
sem alterar proteção e sem considerar final o check antes do teste pelo GitHub.
A automação de eventos de issues e a aquisição das permissões mínimas
precisam ser provadas com dados sintéticos.

| Cenário de prova | Resultado esperado |
|---|---|
| Corpo do PR com caixa obrigatória aberta, inclusive PR só com Refs | Pendente, com a caixa apontada |
| Closes de issue com CA pré-merge aberto ou sem evidência | Pendente, por issue e item |
| Refs parcial, itens declarados comprovados, outros ainda abertos | Conforme, se os demais requisitos forem atendidos |
| Pós-merge válido, com Refs e registro completo | Conforme antes do merge; item continua aberto |
| Feature → branch padrão, task exigível aberta | Pendente, com a task apontada |
| 12 declarações e 10 vínculos reconhecidos | Pendente, listar as duas faltantes; não truncar |
| Um vínculo manual não declarado; outra issue com mesmo número em outro repo | Pendente, comparar pela identidade qualificada |
| Mais de dez tasks já fechadas, em múltiplas páginas nativas | Conferir todas sem gerar Closes individuais |
| Edição de issue após verde sem mudar SHA | Invalidar o resultado anterior e reprovar se abriu uma pendência |
| Falha de API, permissão ou paginação | Não verificado; não passar silenciosamente |
| Keyword apenas em exemplo Markdown; Refs para branch de Feature | Não inventar fechamento nem cobrar vínculo nativo |

Só depois de o piloto passar, conferir o nome real do check nos consumidores
e avaliar mudança nas regras da branch com a coordenação.

[Limites e regras do GitHub](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) · [Paginação GraphQL](https://docs.github.com/en/graphql/guides/using-pagination-in-the-graphql-api)
