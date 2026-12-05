"""Offline, versioned furniture rules and source index. No catalogue tables scraped."""
from dataclasses import dataclass
import math
import re
import sqlite3
import unicodedata

VERSION='2026.12.05'
GEOMETRY='Geometria / identidade dimensional do Forma3D'
BLUM_MOV='https://publications.blum.com/2024/catalogue/pt/413/'
BLUM_MOD='https://publications.blum.com/2024/catalogue/pt/165/'
MDF='https://arauco-qas.arauco.com/brasil/wp-content/uploads/sites/17/2024/05/ARAUCO-MELAMINA-MDF-1-1-2024.pdf#page=2'
TRUPAN='https://arauco.com/brasil/wp-content/uploads/sites/17/2024/05/FICHA-TECNICA-MDF-TRUPAN-ARAUCO-2024.pdf#page=2'
BLUM='https://www.blum.com/br/pt/products/'
@dataclass(frozen=True)
class Entry:
    key:str; category:str; title:str; scope:str; description:str; source:str; url:str=''; tags:str=''

ENTRIES=(
 Entry('vao_livre','Vãos e módulos','Vão interno entre laterais','Laterais retas; espessuras reais.','L − e_esq − e_dir. Se as laterais forem diferentes, informe as duas.',GEOMETRY,tags='largura caixa nicho armario'),
 Entry('altura_livre','Vãos e módulos','Altura interna entre base e tampo','Caixa entre peças conhecidas.','H − base − tampo.',GEOMETRY,tags='altura nicho estante caixa'),
 Entry('colunas_iguais','Vãos e módulos','Largura por vão igual','Só para módulos comprovadamente iguais.','[L − lateral esquerda − lateral direita − (n−1) × espessura da divisória] ÷ n.',GEOMETRY,tags='vao divisor colunas armario estante'),
 Entry('degraus_prateleira','Vãos e módulos','Altura por vão igual com prateleiras','Só para distribuição uniforme dentro do vão.','[Altura interna − n × espessura de prateleira] ÷ (n+1).',GEOMETRY,tags='prateleira altura nicho estante'),
 Entry('profundidade_livre','Vãos e módulos','Profundidade útil por invasões','Descontar apenas partes que ocupam o espaço medido.','Profundidade total menos a soma de frente e fundo que efetivamente entram no vão.',GEOMETRY,tags='profundidade fundo porta caixa'),
 Entry('vao_equipamento','Vãos e módulos','Abertura para equipamento','Modelo exato; afastamentos informados pelo fabricante.','Dimensão exterior do equipamento + folga esquerda + folga direita. Repita por eixo; ventilação e recorte exigem manual.',GEOMETRY,tags='nicho forno geladeira microondas ventilacao'),
 Entry('residuo','Vãos e módulos','Cota restante em uma cadeia','Soma de trechos no mesmo eixo, sem dupla contagem.','Da dimensão total, subtraia o subtotal dos trechos conhecidos.',GEOMETRY,tags='cota resto soma divisoria comprimento'),
 Entry('porta_igual','Portas e folgas','Folhas iguais dentro de uma largura','Vão delimitado; folgas e igualdade confirmadas.','[L − folga esquerda − folga direita − (n−1) × folga entre folhas] ÷ n. Não escolhe a folga.',GEOMETRY,tags='porta frente dobradica armario'),
 Entry('porta_sobreposta','Portas e folgas','Largura de frente com recobrimento','As duas sobreposições já estão definidas.','Vão + sobreposição esquerda + sobreposição direita. Não escolhe calço ou dobradiça.',GEOMETRY,tags='porta sobreposta dobradica calco'),
 Entry('frente_altura','Portas e folgas','Altura de frente embutida','Vão interno e folgas verticais conhecidos.','Vão vertical − folga inferior − folga superior.',GEOMETRY,tags='porta caixa gaveta altura embutida'),
 Entry('generic_drawer','Gavetas e corrediças','Caixa com corrediças laterais','Modelo e duas folgas efetivas já conferidos.','Largura interna − descontos laterais do modelo selecionado. Não use o desconto de outra corrediça.',GEOMETRY,tags='gaveta corrediça vao'),
 Entry('movento_skw','Gavetas e corrediças','MOVENTO 760H/766H: largura livre da gaveta','BLUMOTION 760H ou 766H, técnica de acoplamento; não é largura externa da gaveta.','Valor nominal SKW = LW − 42 mm; tolerância do catálogo +0/−1,5 mm. Consulte as condições de montagem.', 'Blum, Catálogo 2024/2025, p. 413',BLUM_MOV,'blum 760h 766h movento gaveta largura'),
 Entry('movento_skl','Gavetas e corrediças','MOVENTO 760H/766H: comprimento da gaveta','BLUMOTION 760H ou 766H, técnica de acoplamento.','SKL = comprimento nominal NL − 10 mm. Estabilização lateral e outras opções precisam do planejamento.', 'Blum, Catálogo 2024/2025, p. 413',BLUM_MOV,'blum movento 760h 766h comprimento profundidade'),
 Entry('modul_100','Portas e folgas','MODUL 100°: escolher a folga','Aplicação standard. Não usar para outro modelo, curva ou montagem.','A tabela cruza espessura da frente e distância de fixação do caneco. Conferir também raio e ajuste lateral.', 'Blum, Catálogo 2024/2025, p. 165',BLUM_MOD,'blum dobradiça modul 100 folga caneco'),
 Entry('blum_overlay','Portas e folgas','Recobrimento e regulagens: famílias Blum','Valores variam com a série e o ângulo da dobradiça.','Consultar a tabela do modelo antes de definir a posição e a abertura da frente.', 'Blum, Informações sobre sistemas de dobradiças', 'https://publications.blum.com/2026/catalogue/en/737/','blum frente regulagem recobrimento calco'),
 Entry('blum_clip','Portas e folgas','CLIP top BLUMOTION: catálogo e opções','Família de dobradiças; selecionar a variante antes de dimensionar.','Conferir tipo de montagem, ângulo, calço e medidas no programa do fabricante.', 'Blum Brasil',BLUM+'hingesystems/clip-top-blumotion/overview/','clip dobradiça'),
 Entry('blum_mov','Gavetas e corrediças','MOVENTO: manuais oficiais','Família MOVENTO; dimensões não são intercambiáveis com TANDEM.','Usar documentos do modelo selecionado para montagem, comprimentos e acessórios.', 'Blum Brasil',BLUM+'runnersystems/movento/downloads-videos/','blum gaveta manual'),
 Entry('blum_tandem','Gavetas e corrediças','TANDEM: manuais oficiais','Inclui variantes diferentes, inclusive linha para parede lateral de 19 mm.','Identificar a variante no manual antes de derivar largura, profundidade ou ferragens.', 'Blum Brasil',BLUM+'runnersystems/tandem/downloads-videos/','blum gaveta corrediça tandem'),
 Entry('blum_legrabox','Gavetas e corrediças','LEGRABOX: documentação da caixa','Conjunto LEGRABOX; confirmar programa, altura e comprimento específico.','Conferir documentação oficial para dimensões de instalação, frentes e acessórios.', 'Blum Brasil',BLUM+'boxsystems/legrabox/downloads-videos/','blum gaveta box'),
 Entry('blum_tandembox','Gavetas e corrediças','TANDEMBOX antaro: documentação','Família TANDEMBOX antaro; não reutilizar descontos de outra caixa.','Usar o manual do sistema conforme altura, profundidade e acessórios.', 'Blum Brasil',BLUM+'boxsystems/tandembox/tandembox-antaro/downloads-videos/','blum gaveta box antaro'),
 Entry('blum_aventos','Portas e folgas','AVENTOS HK top: documentação','Frente basculante AVENTOS HK top.','Conferir envelope de abertura, interferência e montagem no material da variante.', 'Blum Brasil',BLUM+'liftsystems/aventos-hk-top/downloads-videos/','blum basculante braço aventos'),
 Entry('arauco_melamina','Chapas e materiais','Espessuras de MDF melamínico Arauco','Ficha técnica da linha e revisão citadas; disponibilidade comercial pode variar.','Espessuras nominais listadas: 6, 9, 12, 15, 18 e 25 mm. A lista não identifica a chapa do projeto.', 'Arauco, MDF melamínico, ficha técnica 2024',MDF,'mdf 6 9 12 15 18 25 painel chapa arauco'),
 Entry('arauco_trupan','Chapas e materiais','TRUPAN: dimensões, tolerâncias e propriedades','MDF TRUPAN. Consultar linha, espessura e formato na ficha.','Dados de ficha não substituem a espessura medida e não devem ser generalizados para outras chapas.', 'Arauco, ficha TRUPAN 2024',TRUPAN,'mdf painel chapa trupan tolerância'),
 Entry('franke_box','Bancadas e recortes','Franke BOX: gabarito de recorte','Somente modelos e método de instalação descritos no manual.','Abertura de instalação e dimensões externas da cuba são diferentes. Use o gabarito do modelo.', 'Franke Brasil, manual de montagem de sobrepor', 'https://www.franke.com/content/dam/franke/br/pt/home-solutions/manuais/publicado/15198.pdf#page=1','cuba bancada pia recorte forno gabarito'),
 Entry('unidades','Leitura de medidas','Converter unidades de desenho','Converter somente quando a unidade estiver explícita.','cm × 10, m × 1000 ou pol × 25,4 para obter mm.',GEOMETRY,tags='escala medida cm polegada conversão'),
 Entry('escala','Leitura de medidas','Proporção de uma vista ortogonal','Mesmo plano, uma cota de referência, vista completa e sem perspectiva.','Cota desconhecida = cota conhecida × razão dos comprimentos em pixels. Resultado é estimativa até conferência.',GEOMETRY,tags='foto proporção perspectiva vista'),
 Entry('angulo','Leitura de medidas','Diagonal de um retângulo','Conhecidas duas dimensões perpendiculares.','Diagonal = raiz quadrada de largura² + altura². Não inferir ângulo reto se o desenho não o comprovar.',GEOMETRY,tags='esquadro diagonal bancada'),
)
# Fixed arities and domain checks; catalogue rules never run without the exact model.
CALCS={
 'vao_livre':(('Largura total','Lateral esquerda','Lateral direita'),lambda x:x[0]-x[1]-x[2],()),
 'altura_livre':(('Altura total','Base','Tampo'),lambda x:x[0]-x[1]-x[2],()),
 'colunas_iguais':(('Largura total','Lateral esquerda','Lateral direita','Espessura da divisória','Quantidade de vãos'),lambda x:(x[0]-x[1]-x[2]-(x[4]-1)*x[3])/x[4],(4,)),
 'degraus_prateleira':(('Altura interna','Espessura da prateleira','Quantidade de prateleiras'),lambda x:(x[0]-x[1]*x[2])/(x[2]+1),(2,)),
 'profundidade_livre':(('Profundidade total','Invasão da frente','Invasão do fundo'),lambda x:x[0]-x[1]-x[2],()),
 'vao_equipamento':(('Dimensão externa','Folga esquerda especificada','Folga direita especificada'),lambda x:sum(x),()),
 'residuo':(('Dimensão total','Subtotal cotado'),lambda x:x[0]-x[1],()),
 'porta_igual':(('Largura disponível','Folga esquerda','Folga direita','Folga entre folhas','Quantidade de folhas'),lambda x:(x[0]-x[1]-x[2]-(x[4]-1)*x[3])/x[4],(4,)),
 'porta_sobreposta':(('Vão livre','Sobreposição esquerda','Sobreposição direita'),lambda x:sum(x),()),
 'frente_altura':(('Vão vertical','Folga inferior','Folga superior'),lambda x:x[0]-x[1]-x[2],()),
 'generic_drawer':(('Vão livre','Desconto esquerdo','Desconto direito'),lambda x:x[0]-x[1]-x[2],()),
 'movento_skw':(('Largura livre do armário'),lambda x:x[0]-42,()),
 'movento_skl':(('Comprimento nominal NL'),lambda x:x[0]-10,()),
 'angulo':(('Largura','Altura'),lambda x:math.hypot(*x),()),
}
def field_names(key):
    row=CALCS.get(key)
    if not row:return ()
    return (row[0],) if isinstance(row[0],str) else row[0]

def compute(key,values,product=None):
    if key not in CALCS or len(values)!=len(field_names(key)):
        raise ValueError('Preencha todos os campos da regra.')
    if key.startswith('movento_') and product not in ('760H','766H'):
        raise ValueError('Confirme o modelo BLUMOTION 760H ou 766H.')
    if any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<0 or x>15000 for x in values):
        raise ValueError('Informe valores válidos em mm e as quantidades em números inteiros.')
    for i in CALCS[key][2]:
        if values[i]!=int(values[i]) or not (0 if key=='degraus_prateleira' else 1)<=values[i]<=30:
            raise ValueError('Informe quantidade inteira válida.')
    if values[0]<=0: raise ValueError('A dimensão de referência precisa ser positiva.')
    result=CALCS[key][1](values)
    if not 0<result<=15000: raise ValueError('Medidas incompatíveis: a dimensão calculada não cabe.')
    return result

def normalized(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(s).lower()) if not unicodedata.combining(c))

def search(query='',category=None):
    terms=re.findall(r'[a-z0-9]+',normalized(query))[:12]
    data={d.key:d for d in ENTRIES}
    db=sqlite3.connect(':memory:')
    try:
        db.execute('CREATE TABLE rules(id TEXT PRIMARY KEY,kind TEXT NOT NULL, search_text TEXT NOT NULL)')
        db.executemany('INSERT INTO rules VALUES (?,?,?)',[(e.key,e.category,normalized(' '.join((e.category,e.title,e.scope,e.description,e.source,e.tags)))) for e in ENTRIES])
        parts=(['kind=?'] if category else [])+['search_text LIKE ?' for _ in terms]
        values=([category] if category else [])+['%'+x+'%' for x in terms]
        sql='SELECT id FROM rules'+(' WHERE '+' AND '.join(parts) if parts else '')
        return [data[r[0]] for r in db.execute(sql,values)]
    finally:db.close()

def analysis_context(text):
    q=normalized(text)
    keys={'vao_livre','altura_livre','residuo'}
    if re.search(r'porta|folga|dobrad|frente',q): keys|={'porta_igual','porta_sobreposta','frente_altura','modul_100'}
    if re.search(r'colun|divis|nich|vao|prateleir',q): keys|={'colunas_iguais','degraus_prateleira','profundidade_livre','vao_equipamento'}
    if re.search(r'gavet|corredic',q): keys.add('generic_drawer')
    if re.search(r'\b760h\b|\b766h\b',q): keys|={'movento_skw','movento_skl'}
    if re.search(r'arauco|trupan',q): keys|={'arauco_melamina','arauco_trupan'}
    if re.search(r'cuba|bancada',q): keys.add('franke_box')
    return 'Consulte sem substituir cotas confirmadas. Referência de produto só vale com modelo e montagem compatíveis.\n'+'\n'.join(f'{e.title}: {e.description} Aplicação: {e.scope} Fonte: {e.source}.' for e in ENTRIES if e.key in keys)
