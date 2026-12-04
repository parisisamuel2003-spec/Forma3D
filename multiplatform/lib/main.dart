import 'dart:io';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:google_mlkit_text_recognition/google_mlkit_text_recognition.dart';
import 'package:file_picker/file_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'geometry.dart';
import 'skp_export.dart';

void main()=>runApp(MaterialApp(debugShowCheckedModeBanner:false,title:'Forma3D',theme:ThemeData(useMaterial3:true,colorSchemeSeed:const Color(0xff234b72)),home:const Studio()));
class Studio extends StatefulWidget{
  const Studio({super.key});
  @override State<Studio> createState()=>_StudioState();
}
class _StudioState extends State<Studio>{
  File? photo; String ocr=''; bool busy=false; List<Piece> pieces=[]; double yaw=.65,pitch=.45;
  String status='Adicione uma referência ou crie peças manualmente. IA visual ainda não integrada.';
  void notice(String text){if(mounted)setState(()=>status=text);}
  Future<void> capture(ImageSource source) async{
    try{
      final f=await ImagePicker().pickImage(source:source,maxWidth:2400,imageQuality:95);
      if(f==null||!mounted)return;
      setState((){photo=File(f.path);pieces=[];ocr='';busy=true;});
      final reader=TextRecognizer(script:TextRecognitionScript.latin);
      try{
        final result=await reader.processImage(InputImage.fromFilePath(f.path));
        if(mounted)setState((){ocr=result.text;status='Revise o texto reconhecido e informe as medidas de cada peça.';});
      }finally{await reader.close();}
    }catch(e){notice('Falha ao importar ou reconhecer: $e');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> openProject() async{
    try{
      final result=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['json']);
      if(result==null)return;
      final file=result.files.single.path;
      if(file==null)throw const FormatException('Arquivo inacessível.');
      final model=Model.parse(await File(file).readAsString());
      if(mounted)setState((){pieces=model.pieces;photo=null;ocr='';status='Projeto aberto.';});
    }catch(e){notice('Projeto inválido: $e');}
  }
  Future<void> edit([int? index])async{
    final old=index==null?null:pieces[index];
    final name=TextEditingController(text:old?.name??'Peça ${pieces.length+1}');
    final values=[...(old?.origin??[0.0,0.0,0.0]),...(old?.size??[100.0,100.0,18.0])];
    final fields=values.map((v)=>TextEditingController(text:v.toString())).toList();
    var shape=old?.shape??'box';String? error;
    final result=await showDialog<Piece>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(
      title:Text(old==null?'Nova peça':'Editar peça'),
      content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
        TextField(controller:name,decoration:const InputDecoration(labelText:'Nome')),
        DropdownButton<String>(value:shape,isExpanded:true,items:const [DropdownMenuItem(value:'box',child:Text('Chapa / bloco')),DropdownMenuItem(value:'cylinder',child:Text('Cilindro vertical'))],onChanged:(s)=>update(()=>shape=s!)),
        const Text('Todas as medidas em milímetros. X = largura, Y = profundidade, Z = altura.'),
        for(var i=0;i<6;i++)TextField(controller:fields[i],keyboardType:const TextInputType.numberWithOptions(decimal:true,signed:true),decoration:InputDecoration(labelText:['Posição X','Posição Y','Posição Z','Largura / diâmetro','Profundidade / diâmetro','Altura'][i])),
        if(error!=null)Text(error!,style:const TextStyle(color:Colors.red))
      ])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar')),FilledButton(onPressed:(){
        try{
          final v=fields.map((c)=>double.parse(c.text.replaceAll(',','.'))).toList();
          final p=Piece(name.text.trim(),shape,v.sublist(0,3),v.sublist(3),color:old?.color??0xffe5e1d9);
          final next=[...pieces];if(index==null){next.add(p);}else{next[index]=p;}Model(next);
          Navigator.pop(ctx,p);
        }catch(e){update(()=>error=e.toString());}
      },child:const Text('Salvar'))])));
    name.dispose();for(final c in fields){c.dispose();}
    if(result!=null&&mounted)setState((){if(index==null){pieces.add(result);}else{pieces[index]=result;}status='Peças atualizadas. Confira todas as medidas antes de exportar.';});
  }
  Future<void> export(String format)async{
    final loose=format=='dxf_faces';
    final ext=loose?'dxf':format;
    try{
      final model=Model(pieces);
      final accepted=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Conferir exportação'),content:Text('Dimensões gerais (mm): ${model.bounds.map((n)=>n.toStringAsFixed(1)).join(" × ")}. Possíveis interferências: ${model.overlaps().length}. Confirme as medidas. Não é um projeto executivo validado.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Voltar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Exportar'))]));
      if(accepted!=true)return;
      final dir=await getTemporaryDirectory();final suffix=ext=='dxf'?(loose?'_faces':'_pecas'):'';
      final file=File('${dir.path}/Forma3D_${DateTime.now().millisecondsSinceEpoch}$suffix.$ext');
      if(ext=='skp'){exportSkp(model,file.path);}else{await file.writeAsString(switch(ext){'dxf'=>model.dxf(grouped:!loose),'obj'=>model.obj(),'stl'=>model.stl(),_=>model.json()});}
      await Share.shareXFiles([XFile(file.path)],text:'Projeto Forma3D');
      notice('Arquivo $ext gerado.');
    }catch(e){notice('Falha na exportação: $e');}
  }
  @override Widget build(BuildContext context){
    final model=pieces.isEmpty?null:Model(pieces);
    return Scaffold(appBar:AppBar(title:const Text('Forma3D • Preview'),actions:[IconButton(tooltip:'Abrir projeto',onPressed:openProject,icon:const Icon(Icons.folder_open))]),body:SafeArea(child:ListView(padding:const EdgeInsets.all(16),children:[
      Text('01  Referência',style:Theme.of(context).textTheme.titleLarge),
      const SizedBox(height:8),
      Wrap(spacing:8,runSpacing:8,children:[FilledButton.icon(onPressed:busy?null:()=>capture(ImageSource.camera),icon:const Icon(Icons.camera_alt),label:const Text('Fotografar')),OutlinedButton.icon(onPressed:busy?null:()=>capture(ImageSource.gallery),icon:const Icon(Icons.photo_library),label:const Text('Galeria'))]),
      if(photo!=null)Padding(padding:const EdgeInsets.symmetric(vertical:12),child:Image.file(photo!,height:180,fit:BoxFit.contain)),
      if(busy)const LinearProgressIndicator(),
      if(ocr.isNotEmpty)ExpansionTile(title:const Text('Texto reconhecido localmente'),children:[SelectableText(ocr)]),
      const Divider(height:32),
      Text('02  Componentes (mm)',style:Theme.of(context).textTheme.titleLarge),
      const Text('Nesta prévia, informe as medidas e posições de cada peça.'),
      for(var i=0;i<pieces.length;i++)ListTile(contentPadding:EdgeInsets.zero,title:Text(pieces[i].name),subtitle:Text('${pieces[i].shape} • ${pieces[i].size.join(" × ")}'),onTap:()=>edit(i),trailing:IconButton(icon:const Icon(Icons.delete_outline),onPressed:()=>setState(()=>pieces.removeAt(i)))),
      OutlinedButton.icon(onPressed:()=>edit(),icon:const Icon(Icons.add),label:const Text('Adicionar peça')),
      const Divider(height:32),
      Text('03  Prévia 3D',style:Theme.of(context).textTheme.titleLarge),
      Container(height:300,decoration:BoxDecoration(color:const Color(0xffedf1f5),borderRadius:BorderRadius.circular(16)),child:GestureDetector(onPanUpdate:(d)=>setState((){yaw+=d.delta.dx*.012;pitch=(pitch+d.delta.dy*.012).clamp(-1.5,1.5).toDouble();}),child:CustomPaint(painter:Preview(model,yaw,pitch),child:const SizedBox.expand()))),
      if(model!=null)Text('Dimensões gerais: ${model.bounds.map((v)=>v.toStringAsFixed(1)).join(" × ")} mm • ${model.overlaps().length} possíveis interferências'),
      const SizedBox(height:12),
      Wrap(spacing:8,children:[for(final ext in ['skp','dxf_faces','dxf','obj','stl','json'])OutlinedButton(onPressed:model==null?null:()=>export(ext),child:Text(ext=='dxf_faces'?'DXF • faces soltas':ext=='dxf'?'DXF • por peças':ext.toUpperCase()))]),
      const Padding(padding:EdgeInsets.only(top:8),child:Text('DXF faces soltas: cada superfície é selecionável no AutoCAD. DXF por peças: blocos independentes. Coordenadas em mm; configure a unidade no CAD.')),
      const SizedBox(height:12),Text(status),
    ])));
  }
}
class Preview extends CustomPainter{
  final Model? model;final double yaw,pitch;
  Preview(this.model,this.yaw,this.pitch);
  @override void paint(Canvas canvas,Size size){
    if(model==null)return;
    final faces=<({List<Offset> pts,double depth,Color color})>[];
    final all=<Offset>[];
    for(final p in model!.pieces){
      final projected=p.vertices.map((v){
        final x=v[0]*math.cos(yaw)-v[1]*math.sin(yaw);
        final y=v[0]*math.sin(yaw)+v[1]*math.cos(yaw);
        return (pt:Offset(x,-v[2]*math.cos(pitch)+y*math.sin(pitch)),depth:y*math.cos(pitch)+v[2]*math.sin(pitch));
      }).toList();
      all.addAll(projected.map((v)=>v.pt));
      for(final f in p.faces){
        faces.add((pts:f.map((i)=>projected[i].pt).toList(),depth:f.map((i)=>projected[i].depth).reduce((a,b)=>a+b)/f.length,color:Color(p.color)));
      }
    }
    final minX=all.map((p)=>p.dx).reduce(math.min),maxX=all.map((p)=>p.dx).reduce(math.max),minY=all.map((p)=>p.dy).reduce(math.min),maxY=all.map((p)=>p.dy).reduce(math.max);
    final scale=math.min((size.width-36)/math.max(1,maxX-minX),(size.height-36)/math.max(1,maxY-minY));
    Offset transform(Offset p)=>Offset(size.width/2+(p.dx-(minX+maxX)/2)*scale,size.height/2+(p.dy-(minY+maxY)/2)*scale);
    faces.sort((a,b)=>b.depth.compareTo(a.depth));
    for(final f in faces){
      final path=Path()..addPolygon(f.pts.map(transform).toList(),true);
      canvas.drawPath(path,Paint()..color=f.color);
      canvas.drawPath(path,Paint()..color=const Color(0xff687581)..style=PaintingStyle.stroke..strokeWidth=.7);
    }
  }
  @override bool shouldRepaint(covariant Preview oldDelegate)=>true;
}
