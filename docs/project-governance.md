# Auditoria de governança de um GitHub Project

O validador é informativo, determinístico e offline. Não usa token, não chama a
API, não edita issues, não migra cartões, não decide fechamento e não é check
obrigatório para merge. Uma camada autorizada e separada coleta somente os
dados necessários e os fornece num snapshot JSON. Este componente independe
do CI técnico e da auditoria da estrutura de issues.

## Execução

    python3 governance/validate_project.py --policy policy.json --snapshot snapshot.json
    python3 -m unittest discover -s tests -p test_validate_project.py -v

A política e o snapshot usam JSON estrito; não se interpretam YAML, comentários,
chaves repetidas nem valores não JSON. IDs da API são opacos: não copie o número
do Projeto, título do field ou texto da opção. Mantenha a política e os dados
reais no consumidor privado; não copie credenciais, corpos de issues nem notas
privadas a este repositório.

## Política v1

Use [o JSON Schema](../schemas/project-policy.schema.json) para validação no
editor. O CLI também aplica validação local de formato e consistência, como
exigir exatamente um papel previsto por repositório, rejeitar âncoras fora do
escopo e impedir colisão entre os IDs dos campos de fase, papel e versão.
Exemplo totalmente sintético:

    {
      "schema_version": 1,
      "project_id": "PVT_example",
      "scope": {"repositories": ["example/repo"]},
      "phase_field": "FIELD_STATUS",
      "phases": {"OPTION_TODO": "intake", "OPTION_PROGRESS": "in_progress",
                 "OPTION_DONE": "accepted"},
      "kinds": {"native": {"Feature": "feature", "Task": "task", "Bug": "bug"},
                "plan_anchors": ["example/repo#1"], "plan_labels": ["plan:anchor"]},
      "role": {"field": "FIELD_ROLE", "catalog": {"example/repo": "OPTION_ROLE"}},
      "required_fields": {"by_kind": {"feature": ["FIELD_OBJECTIVE"]}, "by_phase": {}},
      "execution": {"version_field": "FIELD_VERSION"}
    }

- A fase é a interpretação configurada de uma opção nativa. Não mapeie Todo
  para a fase ready sem decisão do Projeto. A opção Done não prova aceite.
- O Type nativo é exigido. A única exceção é uma âncora Plan explicitamente
  listada por referência qualificada. Marcações em labels podem gerar aviso,
  mas não reclassificam uma issue como Plan.
- O papel é comparado pelo ID da opção esperada no catálogo do repositório.
  As listas de campos exigidos por tipo e fase podem conter IDs adicionais.
- Só ready e in_progress exigem assignee e versão ou Backlog aprovado. Por
  padrão, uma versão observada não vazia é válida; para limitar opções,
  configure execution.version_options. Backlog é permitido somente por
  execution.backlog_labels ou pelo par backlog_field/backlog_options
  explicitamente aprovado. Nenhum label genérico é aceito automaticamente.
- Toda Task deve ser uma subissue nativa, independentemente da fase ou de
  indicação de decomposição. Informe parent conforme observado: null quando
  a ausência do vínculo foi confirmada ou omita a chave se a relação não pôde
  ser consultada. Uma declaração confirmada em planned_parent deve coincidir
  com o Parent nativo. A lista de âncoras não isenta uma issue cujo Type nativo
  é Task. Não deduza o Parent pelo título, texto livre ou posição.

## Snapshot v1

O objeto de topo contém schema_version 1, project_id (ID exato ou null quando
ilegível), authorized e complete booleanos e issues (lista). Cada registro
traz id opaco da issue, repo no formato owner/repo, number positivo, native_type
(texto ou null), labels (nomes), state OPEN/CLOSED, member booleano ou null
e fields. A camada de coleta deriva member do Projeto exato e só declara
false com cobertura íntegra. Para fields, use ID do campo como chave; o valor
normalizado é texto/ID de opção ou null para ausência observada. Uma chave
omitida indica leitura não coberta, não campo comprovadamente vazio.

Campos opcionais por issue: assignees é lista (vazia quando comprovadamente
sem responsável) ou null; parent é referência qualificada ou null para ausência
observada; planned_parent é a referência qualificada confirmada no plano;
parent_required é um indicador legado opcional de decomposição e não isenta a verificação do Parent. acceptance_evidenced só recebe
true/false após conferência manual válida do item atual; null/omissão indica
evidência indisponível. Fonte automatizada que leu apenas status, estado,
labels ou referências de PR não pode afirmar aceite. Uma issue em fase
accepted ou fechada sem essa avaliação nunca aparece como concluída pelo
validador.

Exemplo de registro sintético ainda em entrada:

    {"id":"I_example","repo":"example/repo","number":2,
     "native_type":"Task","labels":[],"state":"OPEN","member":true,
     "fields":{"FIELD_STATUS":"OPTION_TODO","FIELD_ROLE":"OPTION_ROLE"},
     "parent":"example/repo#1","parent_required":false,"acceptance_evidenced":null}

O snapshot não autentica por si só a realização da coleta ou a evidência de
aceite. Execute apenas com saída do produtor autorizado e preserve a evidência
separadamente. Não publique registros de consumidores privados.

## Resultados e limitações

| Resultado | Significado | Saída da execução |
| --- | --- | --- |
| COMPLIANT | Item em escopo, pertencente ao Projeto, sem pendência verificada | 0 |
| OUT_OF_SCOPE | Item de outro repositório ou nenhum item avaliado | 0, sem inferir conformidade |
| OUTSIDE_PROJECT | Item em escopo fora do Projeto exato, com leitura suficiente | 1 |
| MISSING_FIELDS | Pendência de tipo, fase, papel, versão, responsável, Parent ou aceite | 1 |
| UNVERIFIED | Acesso, cobertura, identidade, configuração ou evidência insuficiente | 2 |

A saída JSON repete status e contagem por categoria e lista códigos de achado
estáveis com mensagens em português, sem valores de campos ou identidades de
responsáveis. Falha global de autorização, cobertura, configuração ou identidade
tem precedência. Caso A: item fora do Projeto não recebe erros de campos; B:
item ativo sem versão e responsável mostra pendências; C: a mesma situação
com coleta incompleta não permite inferir ausência. O consumidor pode exibir
somente contagens para evitar publicação de IDs privados. Execute a integração
com fonte real autorizada antes de promover o piloto.
