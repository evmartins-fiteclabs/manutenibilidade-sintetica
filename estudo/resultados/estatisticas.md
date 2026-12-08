
## Conjunto compila: 8 tarefas ['T01', 'T02', 'T03', 'T05', 'T06', 'T07', 'T08', 'T09']
- cc_metodo_lizard: mediana H/C/G = 3.5/5.5/4.5; Friedman chi2=0.96 p=0.619
    claudexhumano: maior/igual/menor=(4, 2, 2) r=+0.33
    geminixhumano: maior/igual/menor=(4, 2, 2) r=+0.33
    geminixclaude: maior/igual/menor=(3, 2, 3) r=+0.05
    p Holm = [1, 1, 1]
- cc_classe_sonar: mediana H/C/G = 27.0/28.5/28.0; Friedman chi2=0.96 p=0.619
    claudexhumano: maior/igual/menor=(4, 2, 2) r=+0.43
    geminixhumano: maior/igual/menor=(4, 2, 2) r=+0.33
    geminixclaude: maior/igual/menor=(3, 2, 3) r=+0.05
    p Holm = [1, 1, 1]
- smells_trecho: mediana H/C/G = 0.0/0.0/0.0; Friedman chi2=2.00 p=0.368
    claudexhumano: maior/igual/menor=(0, 8, 0) r=+0.00
    geminixhumano: maior/igual/menor=(1, 7, 0) r=+1.00
    geminixclaude: maior/igual/menor=(1, 7, 0) r=+1.00
    p Holm = [1, 1, 1]
- loc_trecho: mediana H/C/G = 11.5/18.0/14.0; Friedman chi2=2.24 p=0.326
    claudexhumano: maior/igual/menor=(4, 2, 2) r=+0.33
    geminixhumano: maior/igual/menor=(3, 2, 3) r=+0.14
    geminixclaude: maior/igual/menor=(1, 2, 5) r=-0.81
    p Holm = [1, 1, np.float64(0.281)]

## Conjunto plausivel: 5 tarefas ['T01', 'T03', 'T06', 'T07', 'T08']
- cc_metodo_lizard: mediana H/C/G = 3/5/5; Friedman chi2=3.86 p=0.145
    claudexhumano: maior/igual/menor=(3, 2, 0) r=+1.00
    geminixhumano: maior/igual/menor=(3, 2, 0) r=+1.00
    geminixclaude: maior/igual/menor=(2, 1, 2) r=+0.30
    p Holm = [np.float64(0.75), np.float64(0.75), np.float64(0.75)]
- cc_classe_sonar: mediana H/C/G = 31.0/33.0/31.0; Friedman chi2=3.86 p=0.145
    claudexhumano: maior/igual/menor=(3, 2, 0) r=+1.00
    geminixhumano: maior/igual/menor=(3, 2, 0) r=+1.00
    geminixclaude: maior/igual/menor=(2, 1, 2) r=+0.30
    p Holm = [np.float64(0.75), np.float64(0.75), np.float64(0.75)]
- smells_trecho: mediana H/C/G = 0/0/0; Friedman chi2=nan p=nan
    claudexhumano: maior/igual/menor=(0, 5, 0) r=+0.00
    geminixhumano: maior/igual/menor=(0, 5, 0) r=+0.00
    geminixclaude: maior/igual/menor=(0, 5, 0) r=+0.00
    p Holm = [1, 1, 1]
- loc_trecho: mediana H/C/G = 8/15/14; Friedman chi2=3.00 p=0.223
    claudexhumano: maior/igual/menor=(3, 2, 0) r=+1.00
    geminixhumano: maior/igual/menor=(2, 2, 1) r=+0.67
    geminixclaude: maior/igual/menor=(1, 1, 3) r=-0.60
    p Holm = [np.float64(0.75), np.float64(0.75), np.float64(0.75)]

## QP3: diferença de CC do método (modelo - humano) por categoria

### conjunto compila
- autocontido claude: n=2 mediana=3.5 maior/igual/menor=(2, 0, 0)
- autocontido gemini: n=2 mediana=3.5 maior/igual/menor=(2, 0, 0)
- dependente_de_classe claude: n=3 mediana=1 maior/igual/menor=(2, 0, 1)
- dependente_de_classe gemini: n=3 mediana=0 maior/igual/menor=(1, 1, 1)
- dependente_externo claude: n=3 mediana=0 maior/igual/menor=(0, 2, 1)
- dependente_externo gemini: n=3 mediana=0 maior/igual/menor=(1, 1, 1)

### conjunto plausivel
- autocontido claude: n=1 mediana=3 maior/igual/menor=(1, 0, 0)
- autocontido gemini: n=1 mediana=2 maior/igual/menor=(1, 0, 0)
- dependente_de_classe claude: n=2 mediana=1.5 maior/igual/menor=(2, 0, 0)
- dependente_de_classe gemini: n=2 mediana=1.5 maior/igual/menor=(1, 1, 0)
- dependente_externo claude: n=2 mediana=0.0 maior/igual/menor=(0, 2, 0)
- dependente_externo gemini: n=2 mediana=2.5 maior/igual/menor=(1, 1, 0)