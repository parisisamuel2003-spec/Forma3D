import 'dart:math' as math;
import 'dart:convert';
typedef Vec = List<double>;

class Piece {
  final String name, shape;
  final Vec origin, size;
  final int color;
  Piece(this.name,this.shape,this.origin,this.size,{this.color=0xffe5e1d9}) {
    if(name.trim().isEmpty || name.length>100 || !['box','cylinder'].contains(shape) || origin.length!=3 || size.length!=3 ||
       origin.any((v)=>!v.isFinite || v.abs()>15000) || size.any((v)=>!v.isFinite || v<=0 || v>15000)) {
      throw FormatException('Peça inválida: $name');
    }
    if(shape=='cylinder' && (size[0]-size[1]).abs()>0.01) throw FormatException('Cilindro exige diâmetro igual em X e Y.');
  }
  factory Piece.fromJson(Map<String,dynamic> j)=>Piece(j['name'] as String,j['shape'] as String,
    (j['origin_mm'] as List).map((e)=>(e as num).toDouble()).toList(),
    (j['size_mm'] as List).map((e)=>(e as num).toDouble()).toList(),
    color:(j['color'] as int?)??0xffe5e1d9);
  Map<String,dynamic> toJson()=>{'name':name,'shape':shape,'origin_mm':origin,'size_mm':size,'color':color};
  List<Vec> get vertices {
    final x=origin[0],y=origin[1],z=origin[2],w=size[0],d=size[1],h=size[2];
    if(shape=='box') return [[x,y,z],[x+w,y,z],[x+w,y+d,z],[x,y+d,z],[x,y,z+h],[x+w,y,z+h],[x+w,y+d,z+h],[x,y+d,z+h]];
    return [for(final dz in [0.0,h]) for(var i=0;i<48;i++) [x+w/2+w/2*math.cos(i*2*math.pi/48),y+d/2+d/2*math.sin(i*2*math.pi/48),z+dz]];
  }
  List<List<int>> get faces {
    if(shape=='box') return [[3,2,1,0],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7],[4,5,6,7]];
    return [[for(var i=47;i>=0;i--) i],[for(var i=0;i<48;i++) 48+i],for(var i=0;i<48;i++) [i,(i+1)%48,(i+1)%48+48,i+48]];
  }
}
class Model {
  final List<Piece> pieces;
  Model(this.pieces) {
    if(pieces.isEmpty||pieces.length>250) throw FormatException('Projeto deve ter de 1 a 250 peças.');
    if(pieces.map((p)=>p.name.toLowerCase()).toSet().length!=pieces.length) throw FormatException('Cada peça precisa de nome único.');
  }
  factory Model.parse(String value){
    final j=jsonDecode(value) as Map<String,dynamic>;
    if(j['unit']!='mm') throw FormatException('Unidade obrigatória: mm.');
    return Model((j['pieces'] as List).map((x)=>Piece.fromJson(Map<String,dynamic>.from(x as Map))).toList());
  }
  String json()=>const JsonEncoder.withIndent('  ').convert({'unit':'mm','pieces':pieces.map((p)=>p.toJson()).toList()});
  Vec get bounds {
    final pts=pieces.expand((p)=>p.vertices).toList();
    return List.generate(3,(i)=>pts.map((v)=>v[i]).reduce(math.max)-pts.map((v)=>v[i]).reduce(math.min));
  }
  List<String> overlaps(){
    final warnings=<String>[];
    for(var i=0;i<pieces.length;i++){for(var j=i+1;j<pieces.length;j++){
      final a=pieces[i],b=pieces[j];
      if(List.generate(3,(k)=>math.min(a.origin[k]+a.size[k],b.origin[k]+b.size[k])-math.max(a.origin[k],b.origin[k])).every((v)=>v>0.01)){
        warnings.add('${a.name} / ${b.name}');
      }
    }}
    return warnings;
  }

  /// R12 DXF in millimetres. Loose mode exposes each 3DFACE in model space.
  /// Grouped mode retains one INSERT per piece, never a 3DSOLID.
  String dxf({bool grouped=true}){
    final b=StringBuffer(); void pair(int k,Object v){b.writeln(k);b.writeln(v);}
    void sec(String n){pair(0,'SECTION');pair(2,n);}
    void end(){pair(0,'ENDSEC');}
    String layer(int i){
      final label=pieces[i].name.toUpperCase().replaceAll(RegExp(r'[^A-Z0-9_]'),'_');
      final name='PECA_${(i+1).toString().padLeft(3,'0')}_$label';
      return name.length>31?name.substring(0,31):name;
    }
    void face(Piece p,List<Vec> vs,List<int> ids,String layerName,int hidden){
      pair(0,'3DFACE');pair(8,layerName);
      for(var k=0;k<4;k++){
        for(var q=0;q<3;q++){
          pair(10+q*10+k,vs[ids[k]][q]-(grouped?p.origin[q]:0));
        }
      }
      if(hidden!=0)pair(70,hidden);
    }
    void emit(Piece p,String layerName){
      final vs=p.vertices;
      for(final f in p.faces){
        if(f.length==4){face(p,vs,f,layerName,0);continue;}
        // DXF 3DFACE supports three or four vertices. Hide fan diagonals
        // on circular caps, so wireframe views do not show false seams.
        for(var j=1;j<f.length-1;j++){
          final hidden=4|(j>1?1:0)|(j<f.length-2?8:0);
          face(p,vs,[f[0],f[j],f[j+1],f[j+1]],layerName,hidden);
        }
      }
    }
    sec('HEADER');pair(9,r'$ACADVER');pair(1,'AC1009');end();
    sec('TABLES');
    pair(0,'TABLE');pair(2,'LTYPE');pair(70,1);
    pair(0,'LTYPE');pair(2,'CONTINUOUS');pair(70,0);pair(3,'Solid line');
    pair(72,65);pair(73,0);pair(40,0);
    pair(0,'ENDTAB');
    pair(0,'TABLE');pair(2,'LAYER');pair(70,pieces.length+1);
    for(final name in ['0',for(var i=0;i<pieces.length;i++)layer(i)]){
      pair(0,'LAYER');pair(2,name);pair(70,0);pair(62,7);pair(6,'CONTINUOUS');
    }
    pair(0,'ENDTAB');end();
    sec('BLOCKS');
    if(grouped){
      for(var i=0;i<pieces.length;i++){
        final name=layer(i);
        pair(0,'BLOCK');pair(8,'0');pair(2,name);pair(70,0);
        pair(10,0);pair(20,0);pair(30,0);pair(3,name);pair(1,'');
        emit(pieces[i],'0');
        pair(0,'ENDBLK');pair(8,'0');
      }
    }
    end();sec('ENTITIES');
    for(var i=0;i<pieces.length;i++){
      final p=pieces[i];
      if(grouped){
        pair(0,'INSERT');pair(8,layer(i));pair(2,layer(i));
        pair(10,p.origin[0]);pair(20,p.origin[1]);pair(30,p.origin[2]);
      }else{
        emit(p,layer(i));
      }
    }
    end();pair(0,'EOF');return b.toString();
  }
  String obj(){
    final b=StringBuffer('# Forma3D - mm\n');var offset=1;
    for(var i=0;i<pieces.length;i++){
      final p=pieces[i];b.writeln('o p${i+1}_${p.name.replaceAll(RegExp(r'[^a-zA-Z0-9_]'),'_')}');
      for(final v in p.vertices){b.writeln('v ${v.join(' ')}');}
      for(final f in p.faces){b.writeln('f ${f.map((x)=>x+offset).join(' ')}');}
      offset+=p.vertices.length;
    }return b.toString();
  }
  String stl(){
    final b=StringBuffer('solid Forma3D_mm\n');
    for(final p in pieces){final vs=p.vertices;for(final f in p.faces){for(var j=1;j<f.length-1;j++){
      final a=vs[f[0]],c=vs[f[j]],d=vs[f[j+1]];
      final u=List.generate(3,(i)=>c[i]-a[i]),v=List.generate(3,(i)=>d[i]-a[i]);
      final n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
      final l=math.sqrt(n.fold<double>(0,(sum,x)=>sum+x*x));if(l<1e-10)continue;
      b.writeln('facet normal ${n.map((x)=>x/l).join(' ')}\n outer loop');
      for(final p in [a,c,d]){b.writeln('  vertex ${p.join(' ')}');}
      b.writeln(' endloop\nendfacet');
    }}}
    b.writeln('endsolid Forma3D_mm');return b.toString();
  }
}
