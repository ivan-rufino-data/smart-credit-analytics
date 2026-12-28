# D5 · Revisão técnica da Sprint 01

**28/12/2026 · [Parecer](d5.md) · [Retrospectiva](d5_retrospectiva.md)**

Foram inspecionados os cálculos e os testes publicados até o
[commit da D4](https://github.com/ivan-rufino-data/smart-credit-analytics/commit/05db6fc1d1c769898c3605049c17ef63ffb2b56c).
A revisão técnica da própria entrega não equivale a aprovação independente.
Não foi encontrado impedimento para o parecer de inviabilidade no escopo testado.

## Principais achados e tratamento

| Área | Risco examinado | Verificação e resultado |
| --- | --- | --- |
| [D1 · origem](../../scripts/audit_sca_d1.py) | Misturar referência Linux e resultados Windows | A D5 usa o manifesto da execução local e a [auditoria arquivada](audit.json). O teste público da configuração passou. A divergência do XGBoost continua aberta. |
| [D2 · decisão](../../src/politica_credito.py) | Dividir o risco pelo total original ou arredondar na fronteira | A retenção usa toda a carteira elegível. As duas taxas de risco usam as retidas. Frações exatas e centavos preservam os limites. Sem retidas, as taxas ficam indefinidas. |
| [D3 · cortes](../../scripts/avaliar_cortes_d3.py) | Separar empates ou omitir extremos | O gerador usa zero e o sucessor de cada score distinto. A matriz congelada contém 89 índices por modelo. O XGBoost recupera primeiro a precisão de origem. |
| [D4 · economia](../../src/economia_credito.py) | Contar duas vezes perdas e margens | A [reprodução da D4](../../scripts/avaliar_economia_d4.py) conciliou os 534 cálculos nos arquivos versionados. As seis referências de retenção integral apresentaram ganho zero. |
| [D5 · junção](../../scripts/verificar_viabilidade_d5.py) | Combinar o melhor resultado de cortes diferentes ou tratar o texto `0` como verdadeiro | Cada chave de modelo e índice tem exatamente um cenário base e um adverso. O verificador confere as decisões fixas e recalcula os critérios com valores exatos antes da interseção. |

## Cobertura acrescentada na D5

A leitura isolada dos dois resumos da D3 e da D4 não prova que as aprovações
pertencem ao mesmo corte. O novo verificador fecha essa lacuna e interrompe
a execução se a evidência estiver incompleta. Um erro de integridade não pode
gerar um parecer de inviabilidade por ausência de linhas.

Os [nove testes novos](../../tests/test_viabilidade_d5.py) cobrem a decisão
arquivada, exclusões sem sobreposição, reordenação de linhas, cenário ausente,
duplicidade, mudança de corte, indicador econômico incoerente, ponto de equilíbrio
adverso e um controle positivo sintético. Esse último produz `CALIBRATION_PENDING`
sem selecionar modelo ou autorizar implantação.

| Execução de revisão | Evidência |
| --- | --- |
| Suíte anterior | 51/51 testes aprovados |
| Suíte completa | 60/60 testes aprovados em Python 3.13.5 e 3.12.16, Linux |
| Escopo | 267 pares distintos, 534 linhas econômicas, 0 sobreviventes |
| Artefatos locais originais | `NOT_CHECKED` nesta execução pública. A reprodução integral da D1 requer os pacotes do ambiente original. |

```bash
python -I -B scripts/audit_sca_d1.py
python -I -B scripts/avaliar_economia_d4.py --example
python -B -m unittest discover -s tests -q
python -I -B scripts/verificar_viabilidade_d5.py --check
```

A D5 confere a conclusão sobre os agregados congelados. Ela não refaz o
treinamento, não executa inferência e não lê o conjunto reservado. O
[contrato original](../../config/sca/policy_contract.json) continua com o estado
da data em que as premissas foram definidas. O resultado posterior está no
[registro de decisão](d5_decisao.json). Para mudar os dados ou as premissas,
registre um experimento separado.
