# Último Raciocínio — Toy Model Supervisionado

*Abril 2026*

---

## O problema do ground truth

O sistema atual funciona bem **operacionalmente**, mas para publicar você precisa mostrar que **as iterações melhoram algo mensurável**. Sem ground truth, só dá para mostrar "mais campos preenchidos" — não se eles estão *corretos*.

Isso é academicamente indefensável. Qualquer revisor vai perguntar: *"como você sabe que o output do iter 3 é melhor que o do iter 1?"*

---

## Solução: toy model supervisionado

Precisamos de um problema onde:

- O schema seja **conhecido a priori** (campos fixos e tipados)
- As respostas corretas sejam **disponíveis** para comparação (ground truth)
- O conjunto seja **pequeno o suficiente** para o circuito quântico (~4–8 qubits = 4–8 campos)
- O problema seja **real e publicável** (não trivial)

---

## Candidatos avaliados

### SROIE (recomendado para resultado externo)
- Dataset público de recibos escaneados (ICDAR 2019)
- **4 campos fixos**: company, date, address, total → **4 qubits exatos**
- GT limpo, benchmark estabelecido, comparação com SotA possível
- Limitação: não é em português

### Gerador Sintético (recomendado para ablation)
- Criar PDFs com WeasyPrint com schema fixo (ex: nome, CPF, data, valor)
- Controle total do ruído: 0%, 10%, 30% de campos ausentes ou corrompidos
- Contextualmente alinhado com o caso de uso real (licenciamento ambiental BR)
- Sem comparação externa, mas perfeito para isolar variáveis

### FUNSD (para trabalho futuro)
- 199 formulários escaneados com anotação BIO
- Schema variável por documento — mais complexo, menos adequado para o oracle quântico

---

## Estratégia recomendada

```
Fase 1b: Gerador Sintético
  └─ Schema fixo de 4 campos em português
  └─ Ruído controlado (parâmetro de experimento)
  └─ Usa para: curva F1 por iteração, ablation do oracle

Fase 1a: SROIE
  └─ 4 campos, GT público
  └─ Usa para: resultado principal, comparação com SotA
```

**Por que começar pelo sintético?**  
Com 4 campos = 4 qubits, o circuito Grover é mínimo e completamente verificável — você sabe exatamente qual estado binário (`1111`) deve ser amplificado. O experimento é limpo, reprodutível e explicável.

---

## O que os experimentos precisam mostrar

### Avaliação clássica
- F1 por campo em função do número de iterações
- Hipótese: F1 cresce monotonicamente de iter 1 a iter 5
- Se platô em iter 3 → argumento para early stopping adaptativo

### Avaliação quântica
- Com n=4 campos: Grover converge em `⌊π/4·√(16/M)⌋` iterações
- Comparar: (a) enumeração clássica dos 2⁴=16 estados vs (b) Grover em O(√16)=4 iterações
- Resultado esperado: equivalentes em exatidão, quadrático em eficiência no simulador

### Limitação honesta (obrigatória no paper)
O oracle semântico **não tem paralelismo quântico real** — o LLM roda classicamente. A vantagem quântica está apenas na *busca* pelo estado de extração válido (Grover), não na inferência dos campos. Isso precisa estar explícito na Seção de Limitações para passar peer review.

A vantagem real de qubits só emerge em `n_qubits > 20`, além da capacidade NISQ atual. O caminho correto a longo prazo é compilar o oracle semântico para um circuito quântico via síntese automática (Roetteler et al.).

---

## Conexão teórica que justifica a analogia

O loop CoT é um **processo de inferência em tempo de teste** (Test-Time Training / TTT) sem atualização de pesos. Cada iteração é uma *amostra* do LLM sobre o mesmo documento.

A analogia quântica é:
- Múltiplas amostras CoT ≈ caminhos em superposição
- Consenso entre iterações ≈ interferência construtiva
- Validação schema → `bit_vector` ≈ oracle de fase ($U_f|x\rangle = (-1)^{f(x)}|x\rangle$)
- Extração final ≈ colapso pelo estado mais amplificado

**Ressalva**: é uma analogia estrutural, não física. O LLM não é um computador quântico. A contribuição é usar Grover para *buscar* o estado de extração válido de forma eficiente, não para executar a extração em si.

---

## Próximos arquivos a criar

```
moon_cot/datasets/
  base.py           # ExtractionSample dataclass
  synthetic.py      # gerador de PDFs com GT controlado
  sroie.py          # loader do dataset SROIE

academic/
  paper.tex         # draft LaTeX (template LNCS ou IEEE)
  figures/          # diagramas arquitetura, curvas F1, circuito Grover

tests/
  test_datasets.py
  test_eval.py
```
