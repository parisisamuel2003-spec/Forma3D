# Experimento: associar cotas à linha da medida

O leitor encontra o texto e segmentos candidatos; um classificador linear compacto ordena os segmentos.
Saída **somente diagnóstica**. Não preenche cotas, não altera um projeto, não interfere no Qwen ou no CAD. 
Não sai nenhuma imagem do computador para inferência.

## Rodar

- Treinar novamente: `OPENBLAS_NUM_THREADS=1 python train_cota_rank.py` (NumPy só no treino).
- Testes: `python -m unittest -v test_cota_rank` (PyMuPDF para o teste de PDF).
- Investigar um PDF vetorial: `python cota_pdf_probe.py desenho.pdf --page 1`.
- Inferência: Python padrão, pesos em `cota_rank_model.json`. Não depende de ONNX nesta versão.

## Ensaio inicial

4.200 associações sintéticas de treino. Calibração e prova com outras sementes e outros estilos de distribuição.
Na prova principal, de 1.400 cotas com correspondência, o modelo acertou o primeiro lugar em 1.250
(89,3%); a regra geométrica usada como controle acertou 1.007 (71,9%). A regra do concorrente
é um controle experimental, não uma medição do motor atual do Forma3D.

Somando os 600 casos ambíguos/sem a linha correta, o limite de confiança sugeriu 776 associações,
751 corretas (96,8%). Houve 25 associações incorretas, 16 delas quando deveria se abster.
Num estilo mais afastado dos de treino acertou 746/850 na primeira opção e 357/377 nas sugestões aceitas.
O tempo do algoritmo é medido separadamente da leitura do PDF, extração de linhas, OCR e geração CAD.
O arquivo de pesos tem menos de 1 KB. Não há benchmark no PC de 8 GB.

A extração de linhas foi checada separadamente em dois PDFs vetoriais gerados, um com texto
horizontal e outro rotacionado. A prova em escala parte de linhas e caixas simuladas, não de fotos.
Não suporta automaticamente PDF escaneado, setas complexas, cotas sem unidade, associação a uma
peça 3D ou escolha de eixo físico. Não é evidência de precisão em projetos reais.

## Antes de integrar

Testar PDF vetorial real primeiro, com desenhos anotados por uma pessoa e separados por
origem/projeto entre treino e validação. Medir erro silencioso, abstenção, falsos candidatos
e tempo total na máquina de 8 GB. Comparar também à leitura atual do Forma3D. Até lá,
usar apenas para sugerir, nunca preencher a medida do móvel automaticamente.
