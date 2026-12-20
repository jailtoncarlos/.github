# Plano de adoção de tipos de issue nativos

**Escopo:** repositórios próprios da conta que adotarem esta política. Primeira onda: Public Data. O inventário abrange a conta inteira; forks, repositórios arquivados ou sem gerenciamento de issues são classificados antes de qualquer alteração. Não aplicar a outros proprietários.

## Política

- `Feature`, `Task` e `Bug` são tipos nativos, não labels de classificação.
- Toda Task é subissue com pai nativo. Uma Task sem pai volta à triagem; não inferir pai a partir de título, numeração ou citações. O tipo Bug não vira Task só por ganhar pai.
- Feature organiza a entrega; a implementação está nas Tasks. Não referencie Feature em mensagens de commit. No corpo do PR, `Refs` pode contextualizar sem fechar. Intenção de fechamento da Feature só é permitida em PR para `main`; isso não dispensa CA/DoD, revisão e aceite.
- Um plano ou âncora não vira Feature por conveniência. Preserve marcadores usados para plano, prioridade, segurança, componente, automações e outros propósitos distintos.

## Ondas e critérios de passagem

1. **Inventário em leitura.** Paginar os repositórios e issues abertas e fechadas alcançáveis. Registrar o tipo nativo atual, labels candidatas, usos em PR, pai, Project e consumidores do texto da label (filtros, workflows, scripts, templates, AGENTS e documentação). A ausência de acesso não equivale a ausência de uso. Dados de repositórios privados e exportações ficam em local restrito.
2. **Simulação.** Mapear apenas labels confirmadas como classificadoras de um único tipo, por repositório. Variações `level:*`, `nivel:*` e `type:*` são candidatas, não equivalências automáticas. Não sobrescrever tipo nativo existente. Separar conflito de tipo, múltiplas labels, Bug versus Task, Task sem pai, uso ambíguo e issue sem sinal. Revisar individualmente ou manter pendente.
3. **Public Data.** Provar primeiro em Public Data Analytics e SIA com casos válidos, conflitantes e sem acesso. Registrar evidência por identificador da issue e tipo antes/depois. Migrar os demais participantes do ecossistema após a prova e sem remover labels durante esta fase.
4. **Demais repositórios.** Repetir por lotes revisáveis, começando por ativos com adoção simples. Aplicar só o tipo nativo e preservar estado, autorizações, corpo, pai, projetos e demais metadados. Exercitar idempotência: uma segunda comparação não deve propor alterações para itens migrados e não deve sobrescrever mudança concorrente.
5. **Troca dos consumidores.** Migrar Issue Forms, CI, visualizações de Projects e consultas que leem labels, trocar os filtros para o campo nativo e confirmar equivalência de resultados. Manter fallback legado apenas na janela de transição. Antes da retirada, testar com uma issue nova já criada com tipo nativo, sem depender de label de classificação.
6. **Exclusão das labels obsoletas, por repositório.** Só retirar uma label depois de verificar: nenhuma issue aberta ou histórica fica sem o tipo equivalente, nenhum PR perde semântica, nenhum consumidor ativo depende dela e há inventário privado de vínculos e metadados para recuperação. Para caso conflituoso, privado inacessível ou uso secundário, a label não entra no lote. Não confundir remover labels classificadoras com apagar labels de propósito distinto. Em cada lote, publicar resumo das contagens, opções verificadas, exclusões e pendências sem expor conteúdo privado.

A ferramenta de inventário não concede escrita. A adoção de tipos não muda estado das issues nem protege branches. A prova dos novos checks começa em modo informativo; converter em proteção requer validação separada.

Fontes: [Tipos nativos em contas pessoais](https://docs.github.com/en/rest/users/issue-types) e [vínculos de fechamento do GitHub](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue).
