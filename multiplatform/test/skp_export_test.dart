import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:openskp/openskp.dart';
import '../lib/geometry.dart';
import '../lib/skp_export.dart';
void main(){
 test('SKP de mesa redonda preserva dois componentes',(){
  final dir=Directory.systemTemp.createTempSync('forma3d');
  try{
   final p=dir.path+'/mesa.skp';
   exportSkp(Model([Piece('Tampo','cylinder',[0,0,720],[1000,1000,30]),Piece('Base','cylinder',[400,400,0],[200,200,720])]),p);
   final parsed=SkpFile.fromBuffer(File(p).readAsBytesSync()).parse();
   expect(parsed.root.instances.length,2);
  }finally{dir.deleteSync(recursive:true);}
 });
}
