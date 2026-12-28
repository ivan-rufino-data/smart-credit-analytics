# Sprint 01 · Retrospectiva e próximos passos

**Posição em 28/12/2026 · [Parecer de viabilidade](d5.md) · [Revisão técnica](d5_revisao.md)**

## Prazo, esforço e aceite

O objetivo técnico foi respondido. Os três rankings avaliados não oferecem
um corte que satisfaça as condições simultâneas de volume, risco e retorno.
O GitHub registra quatro entregas aceitas e uma em revisão. O aceite da
D5 encerra a sprint sem autorizar a seleção de um modelo.

| Entrega | Previsão | Entrega técnica | Aceite no GitHub | Evidência |
| --- | --- | --- | --- | --- |
| [D1 · Integridade](https://github.com/ivan-rufino-data/smart-credit-analytics/issues/1) | 18/12 | 18/12 | 22/12 | [Auditoria](d1.md) |
| [D2 · Regras](https://github.com/ivan-rufino-data/smart-credit-analytics/issues/2) | 21/12 | 19/12 | 22/12 | [Testes e critérios](d2.md) |
| [D3 · Cortes](https://github.com/ivan-rufino-data/smart-credit-analytics/issues/3) | 22/12 | 22/12 | 22/12 | [Exclusões](d3_exclusoes.csv) |
| [D4 · Economia](https://github.com/ivan-rufino-data/smart-credit-analytics/issues/4) | 23/12 | 23/12 | 28/12 | [Resumo por modelo](d4_resumo.csv) |
| [D5 · Parecer](https://github.com/ivan-rufino-data/smart-credit-analytics/issues/5) | 24/12 | 28/12 | Em revisão | [Decisão](d5_decisao.json) |

Datas de dezembro de 2026, no horário de São Paulo. A entrega técnica usa
a data do commit. O aceite usa o encerramento da issue como concluída.

- **Prazo.** Janela prevista de 18 a 24/12. O parecer foi entregue em 28/12,
  quatro dias corridos após o previsto. O aceite formal da D5 ainda está pendente.
- **Esforço.** Previsão de 10 h, com 2 h por entrega. Estimativa acumulada
  informada pelo responsável em 28/12 de aproximadamente 9 h. Diferença
  estimada de −1 h (−10%) até esta revisão. Sem apontamentos por tarefa, o
  desvio por dia e o esforço até o encerramento permanecem desconhecidos.
- **Acompanhamento.** As 20 tarefas técnicas estão marcadas. Quatro de cinco
  entregas foram formalmente aceitas (80%). O tempo de calendário inclui a
  espera entre publicação e aceite. Não se pode atribuir o atraso a uma causa
  específica com os registros disponíveis.

## O que manter e o que corrigir

**Manter.** Congelar entradas e premissas, contabilizar exclusões sem
sobreposição e reconciliar o ganho por duas contas independentes.
A política com maior ganho entre os 42 cortes no cenário adverso ainda tem
contribuição negativa. Exibir as duas métricas juntas evitou interpretar
redução de prejuízo como lucro.

**Corrigir.** Registrar as horas e a data da revisão ao concluir cada entrega.
Manter a divergência do XGBoost como pendência técnica até uma repetição
controlada no ambiente canônico. A causa permanece em aberto e impede
promover esse modelo. A calibração e a confirmação estatística também
permanecem pendentes.

## Prioridade única proposta para a Sprint 02

**Verificar se a ordenação do risco em contratos de maior valor se mantém ao
longo do tempo.** A menor exposição em default observada com volume suficiente
foi 7,91%. O equilíbrio adverso exige aproximadamente 5,06%. Precisamos
entender se o problema de concentração se repete antes de aumentar a
complexidade dos modelos.

1. Antes de ajustar qualquer modelo, registrar as três janelas temporais
   de desenvolvimento, o atraso de 90 dias dos rótulos, os tratamentos de empate
   e as faixas de valor. Definir as faixas apenas com dados de treino de cada janela.
2. Usar previsões fora da amostra dentro do desenvolvimento. Para cada janela
   e modelo, apresentar volume, defaults, exposição e contribuição adversa por
   faixa. Preservar as mesmas regras. Não usar a validação para ajustar
   calibradores e não reabrir os 324 registros reservados.
3. **Aceite proposto.** Entregar uma tabela que reconcilie as faixas com a
   carteira de cada janela, incluindo linhas sem eventos e casos de baixa
   amostragem. Informar em quantas janelas o ganho por rótulos foi não negativo
   para o procedimento pré-definido. O protocolo exige ao menos duas de três
   para estabilidade. Publicar também os resultados desfavoráveis. Se a
   cobertura for insuficiente, documentar a limitação e o plano de coleta.

A investigação é uma entrega de desenvolvimento. O avanço para confirmação
dependerá de um candidato elegível, um protocolo congelado e uma amostra
independente.
