import 'package:flutter_test/flutter_test.dart';
import '../lib/geometry.dart';
void main(){
 test('mesa redonda com base central e tampo independente',(){
   final model=Model([Piece('Tampo','cylinder',[0,0,720],[1000,1000,30]),Piece('Base central','cylinder',[400,400,0],[200,200,720])]);
   expect(model.bounds,[1000,1000,750]);expect(model.pieces.first.vertices.length,96);
   expect(model.overlaps(),isEmpty);expect(Model.parse(model.json()).pieces.length,2);
   expect('INSERT'.allMatches(model.dxf()).length,2);
   expect(model.stl(),contains('endsolid'));expect(model.obj(),contains('o p2_Base_central'));
 });
 test('mesa com quatro pés, não duas laterais',(){
   final model=Model([Piece('Tampo','box',[0,0,720],[1200,800,30]),for(var i=0;i<4;i++) Piece('Pe $i','box',[(i%2)*1100.0,(i~/2)*700.0,0],[100,100,720])]);
   expect(model.pieces.length,5);expect(model.bounds,[1200,800,750]);expect(model.overlaps(),isEmpty);
 });
 test('dimensões impossíveis e unidades inválidas são rejeitadas',(){
   expect(()=>Piece('x','box',[0,0,0],[10,0,10]),throwsFormatException);
   expect(()=>Model.parse('{"unit":"cm","pieces":[]}'),throwsFormatException);
   expect(()=>Piece('x','cylinder',[0,0,0],[10,20,10]),throwsFormatException);
 });
 test('interferência volumétrica sinalizada',(){
   final model=Model([Piece('A','box',[0,0,0],[10,10,10]),Piece('B','box',[5,5,5],[10,10,10])]);expect(model.overlaps().length,1);
 });

 test('DXF por faces exporta seis quadriláteros soltos por chapa sem INSERT ou sólido',(){
   final model=Model([Piece('Tampo','box',[100,200,720],[1200,800,30]),Piece('Pe','box',[100,200,0],[100,100,720])]);
   final dxf=model.dxf(grouped:false);
   final pairs=dxf.trim().split('\n');
   final entities=<Map<int,String>>[];
   Map<int,String>? current;
   for(var i=0;i<pairs.length;i+=2){
     final code=int.parse(pairs[i]);final value=pairs[i+1];
     if(code==0){
       if(value=='3DFACE'){current={};entities.add(current);}else{current=null;}
     }else if(current!=null){current[code]=value;}
   }
   expect(entities.length,12);
   expect(dxf, isNot(contains('\nINSERT\n')));
   expect(dxf, isNot(contains('\n3DSOLID\n')));
   expect(entities.map((e)=>e[8]).toSet(),{'PECA_001_TAMPO','PECA_002_PE'});
   for(final e in entities){
     final corners=[for(var j=0;j<4;j++) '${e[10+j]},${e[20+j]},${e[30+j]}'];
     expect(corners.toSet().length,4);
     expect(e[70],isNull);
   }
   final x=[for(final e in entities)for(var j=0;j<4;j++)double.parse(e[10+j]!)];
   expect(x.reduce((a,b)=>a<b?a:b),100);
   expect(x.reduce((a,b)=>a>b?a:b),1300);
   expect('\nINSERT\n'.allMatches(model.dxf()).length,2);
 });
 test('DXF circular usa 48 laterais e 92 triângulos de tampa, sem sólidos',(){
   final model=Model([Piece('Tampo','cylinder',[0,0,0],[1000,1000,30])]);
   final dxf=model.dxf(grouped:false);
   expect('\n3DFACE\n'.allMatches(dxf).length,140);
   expect(dxf,isNot(contains('\nINSERT\n')));
   expect(dxf,isNot(contains('\n3DSOLID\n')));
   expect(dxf,contains('\n70\n13\n'));
 });
}
