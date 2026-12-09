# Forma3D — etapas até a primeira versão funcional

Revisão: 09/12/2026. As metas abaixo são critérios de aceite, não resultados já obtidos.

## Ponto de partida e escopo

Já sabemos exportar chapas e volumes de referência editáveis. Ainda não reconstruímos de forma confiável um móvel inteiro a partir de um PDF escolhido por outra pessoa.

**Funcional para o primeiro lançamento** significa: importar um PDF cotado e exportar móveis de tipos declarados, montados e editáveis no SketchUp; quando faltarem informações, pedir somente a cota ou vista necessária. O primeiro escopo é marcenaria retangular: armários, estantes e gaveteiros. Projetos em L/U, curvas e fotos entram em fases posteriores. São escopos diferentes, não uma promessa de que qualquer desenho permite fabricação.

## Ordem de execução

- [ ] **1. Criar o teste de referência.** Escolher um armário reto inédito com frente, planta, corte e cotas suficientes, sem usar as medidas dele como regras do programa. Antes de rodar, registrar as peças esperadas, quantidades, dimensões e posições, com página/vista de origem. Criar um segundo PDF de controle removendo a espessura de uma prateleira. Manter material interno só onde houver autorização, sem subir para o repositório.
- [ ] **2. Associar as cotas às peças.** Ligar texto, linha de cota, contorno, vista e unidade; cruzar dimensões comuns entre frente, planta e corte. Marcar duas medidas discordantes como conflito, sem escolher a mais cômoda. Prova: cada medida confirmada é rastreável ao PDF.
- [ ] **3. Montar e exportar o armário inteiro.** Gerar laterais, base, tampo, fundo, portas, prateleiras ou divisórias conforme o desenho. No SKP, cada peça deve estar na posição certa e ser editável separadamente. Prova: comparar contagem, medidas e posições com a referência e reabrir o arquivo no SketchUp.
- [ ] **4. Tratar falta de dados sem chute.** No PDF de controle, perguntar apenas a espessura da prateleira. Após a resposta, concluir a montagem. Quando faltar uma vista ou houver conflito, mostrar só a prévia confirmada e explicar por que não há exportação completa. Exportar apenas volumes de referência quando couber, claramente rotulados.
- [ ] **5. Generalizar com documentos nunca usados para ajustar o código.** Repetir em armários, estantes e gaveteiros de origens diferentes. Variar unidade, escala, layout, quantidade de páginas e posição das vistas. Incluir o documento da supervisora se for autorizado e o PDF de trabalho como controle local. Separar os casos de ajuste dos testes de aceite.
- [ ] **6. Validar a versão de lançamento.** Testar instalação em outra máquina Windows, importação e exportação sem internet, recuperação após erro e abertura do SKP no SketchUp. Verificar que o usuário consegue concluir sem auxílio de quem desenvolve. Preservar o executável anterior para retorno se o novo falhar.
- [ ] **7. Ampliar a cobertura após a versão base.** Bancadas em L/U com cortes, curvas com perfis e raios confirmados, fotos e scans com OCR, e fabricação com recortes, furação, ferragens e tolerâncias validadas. Avaliar IA visual onde a leitura vetorial não basta; a IA sugere associações e a geometria valida medidas.

## Critério de liberação proposto

Prova ponta a ponta: **PDF original → peças com cotas rastreáveis → montagem → SKP editável**. Para não confundir demonstração com cobertura, usar pelo menos 20 casos inéditos: 15 completos (cinco por família inicial) e cinco com cotas ou vistas ausentes, ou contraditórias. Só chamar os tipos anunciados de funcionais se os casos completos gerarem os modelos esperados e os incompletos indicarem corretamente o que falta. Uma medida inventada aceita como confirmada bloqueia a liberação. Registrar tempo e RAM de cada teste; publicar limites observados, sem prometer desempenho ainda não medido.

## Primeiro cartão de execução

**PDF completo de armário reto → SKP montado; variante incompleta → uma pergunta precisa.** Para cada peça, registrar nome, quantidade, três dimensões, posição e fonte. A primeira entrega não precisa resolver L/U, curvas ou ferragens: precisa provar o caminho comum sem código específico para aquele desenho.
