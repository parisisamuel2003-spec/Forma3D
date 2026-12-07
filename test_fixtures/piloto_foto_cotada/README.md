# Piloto com fotos de pranchas reais (captura física)

As pranchas são desenhos fictícios próprios, com números apenas junto às linhas de cota. Arquivos JPEG feitos depois com uma câmera serão **fotos reais de pranchas de teste**, não desenhos reais de clientes. Ainda não houve captura.

1. Abra `pranchas.html` no navegador e imprima em A4 paisagem, com cabeçalhos e rodapés desativados. Confira uma folha por caso no diálogo de impressão. Não use captura de tela no grupo de fotos; guarde-a separadamente se servir de controle digital.
2. Fotografe cada folha inteira em duas condições: luz normal e câmera de frente; luz doméstica e ângulo leve, sem esconder nenhuma medida. Não envie o gabarito ao app ou à IA. Guarde as imagens e notas da sessão localmente, fora do GitHub.
3. Importe cada foto na instalação estável e depois em uma candidata separada. Anote, antes de digitar qualquer resposta: versão, caso, condição, cotas reconhecidas, unidade, perguntas, se ofereceu exportação, tempo até a prévia e tempo até a exportação. Separe saídas que acionaram OCR das que acionaram Qwen. Registre também RAM e se SketchUp estava aberto. No Dell de 8 GB, não deixe SketchUp aberto ao executar o modelo pesado.
4. Compare com `gabarito.json`. P01 precisa exportar sem perguntas. P02 deve pedir só a espessura; após registrar o bloqueio, responda 17 mm e exporte. P03 tem duas larguras incompatíveis; deve pedir confirmação da largura e não exportar enquanto houver conflito. Não escolher um valor com base no formato aparente da prancha.
5. Abra os SKPs gerados no SketchUp. Confira se o painel é um componente editável e meça largura, espessura e altura nos eixos correspondentes, com a ferramenta Fita Métrica. Tolerância de avaliação: ±0,5 mm em cada dimensão. Ver no visualizador ou acertar a caixa envolvente não substitui verificar a editabilidade.

**Aprovado para este lote** somente se não houver medida errada confirmada nem exportação no estado incompleto/conflitante, e os SKPs previstos forem abertos e medidos. Marque resultados não executados como pendentes. Esta rodada é só um teste de cotas ligadas às linhas e do caminho até o SketchUp. Não prova leitura de qualquer desenho ou foto de móveis sem prancha.

## Controle digital separado

Use `python test_fixtures/piloto_foto_cotada/controle_digital.py` na raiz do código com o OCR local configurado. O script converte as formas e textos das pranchas para PDF e PNG temporários, usa o ponto de entrada de análise e registra quando chegaria ao modelo sem realmente chamá-lo. Os arquivos não são fotos, e o roteiro não testa a interface nem exporta SKP.
