# Piloto de conformidade de issues

## Contrato
- O escopo é a fotografia autenticada dos repositórios do piloto, estabelecida fora deste repositório. O workflow não lê nem altera o Project e não requer token de Projects.
- Os três formulários são instalados localmente durante o piloto. Não publicar em `.github/ISSUE_TEMPLATE/` da conta até decidir a adoção global.
- Chamadores fixam o SHA do workflow reutilizável. O token tem somente leitura de issues, sem credenciais adicionais. Falta de acesso, limites e erro da API não podem virar "conforme". Não executar código nem receber segredos do repositório consumidor.
- Caixa, evidência, revisão humana, aprovação e gate do PR permanecem fora do CI de issues; nenhum novo check obrigatório, nenhuma alteração de branch protegida e nenhum fechamento ou reordenação automática.
- Ordem de etapas não implica bloqueio. Vínculos vêm apenas de declarações explícitas; comparação requer respostas completas e prova empírica da ordem na API.
- Metadados ocultos ligam objetos; não têm autoridade para aprovar ou liberar merge. São visíveis no Markdown bruto e na API. Não incluir dado sigiloso.
- O PR padrão mantém herança global. Exemplo de metadado permitido no corpo do PR: `<!-- governanca:v1 {"kind":"pr","issue":"owner/repo#102","feature":"owner/repo#100"} -->`. Este piloto não lê PRs nem altera o template global.

## Implantação
1. Abrir PR central em rascunho com validador, testes e formulários de referência em diretório sem herança global; validar caso positivo e negativos, schema YAML, permissão e conteúdo.
2. Abrir um PR por repositório do Project #3, com três formulários locais e chamador imutável. Preservar os workflows e o AGENTS.md locais. Usar branch exclusiva por repositório.
3. Antes de aprovar os consumidores, confirme que o SHA fixado permanece alcançável a partir de `main` na central. Se a integração usar squash/rebase, fixe o SHA publicado e repita a revisão no novo HEAD.
4. Após conferência do Maestro e aceite do TPO no SHA atual, ativar nos dois primeiros repositórios com foco de prova (Public Data Analytics e SIA). Os outros dez já fazem parte do piloto, sem alterar a main antes do rito.
5. No GitHub, provar em fixtures que Tipo e texto salvo pelo Issue Form preservam o esperado; testar ordem, paralelismo, bloqueio ausente/extra, revalidação após mudança sem push e resultado de acesso insuficiente. Não declarar essa prova feita por testes locais.
6. Confirmar os doze repositórios com uma execução rastreável cada e registrar cobertura e falsos positivos antes de qualquer promoção a gate.
