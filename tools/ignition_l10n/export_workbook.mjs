import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const root = path.resolve(process.argv[2] || process.cwd()).replaceAll('\\','/');
const out = path.resolve(process.argv[3] || `${root}/outputs/ignition-l10n`).replaceAll('\\','/');
const catalog = JSON.parse(await fs.readFile(process.argv[4] || `${root}/artifacts/l10n-export/catalog.json`, 'utf8'));
const assetAudit = process.argv[5] ? JSON.parse(await fs.readFile(process.argv[5], 'utf8')) : null;
await fs.mkdir(out, { recursive: true });
const destination=path.join(out,'Ignition_英文汉化校对表.xlsx');
try { await fs.access(destination); throw new Error('Existing proofreading workbook is preserved; choose a new output directory'); }
catch(e) { if(e.code!=='ENOENT') throw e; }
const wb = Workbook.create();
const main = wb.worksheets.add('游戏汉化表');
const refs = wb.worksheets.add('已有人工字幕');
const inventory = wb.worksheets.add('提取核对');
const display = s => [...s].map(c => c.charCodeAt(0) >= 0xe000 && c.charCodeAt(0) <= 0xf8ff ? `<U+${c.charCodeAt(0).toString(16).toUpperCase()}>` : c).join('');
const literal = s => typeof s === 'string' && s.startsWith('=') ? `'${s}` : s;
const widths = (sh, values) => values.forEach((v,i)=> sh.getRangeByIndexes(0,i,1,1).format.columnWidth=v);
function base(sh, end, cols, title, note) {
  sh.showGridLines = false;
  sh.getRangeByIndexes(0,0,end,cols).format.font = { name:'Arial',size:11,color:'#202A35' };
  sh.getRangeByIndexes(0,0,end,cols).format.verticalAlignment='center';
  sh.getRangeByIndexes(0,0,end,cols).format.rowHeight=22;
  sh.getRange('A2').values=[[title]];
  sh.getRange('A2').format.font={name:'Arial',size:15,bold:true,color:'#203D59'};
  sh.getRange('A3').values=[[note]];
  sh.getRange('A3').format.font={name:'Arial',size:10,color:'#586674'};
  sh.getRangeByIndexes(3,0,1,cols).format.borders={bottom:{style:'thin',color:'#A7B5C4'}};
  sh.freezePanes.freezeRows(7);
}
function table(sh, rows, headers, name) {
  const n=rows.length;
  sh.getRangeByIndexes(6,0,1,headers.length).values=[headers];
  sh.getRangeByIndexes(7,0,n,headers.length).values=rows.map(r=>r.map(literal));
  const t=sh.tables.add(sh.getRangeByIndexes(6,0,n+1,headers.length),true,name);
  t.style='TableStyleLight9';
  t.showFilterButton=true;
  sh.getRangeByIndexes(6,0,1,headers.length).format={fill:'#284C6E',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},horizontalAlignment:'center',verticalAlignment:'center',rowHeight:29,wrapText:true};
  return t;
}
const rank=['subtitles_proj_en.stz','frontend_en.stz','mcmsgs_en.stz','popups_en.stz','software_hacking_en.stz'];
const ordered=[...catalog.records].sort((a,b)=>{
 const ai=rank.indexOf(a.resource),bi=rank.indexOf(b.resource);
 return (ai<0?100:ai)-(bi<0?100:bi);
});
const n=ordered.length, end=7+n;
base(main,end,11,'死亡空间：导火索 英文汉化校对表',`${n.toLocaleString('en-US')} 条原生英文 TEXT（含独立 DAT）；机翻为待校对初稿，人工定稿列供修改后回填。`);
widths(main,[32,72,50,50,14,40,33,13,67,67,40]);
main.getRange('A4').values=[['<U+F000> 等为手柄图标；请保留。人工校对完成后，将状态改为“已校对”。']];
main.getRange('A4').format.font={name:'Arial',size:10,color:'#586674'};
main.getRange('A5:F5').values=[['已校对',null,'待校对',null,'保留原文',null]];
main.getRange('B5').formulas=[[`=COUNTIFS(E8:E${end},"已校对")`]];
main.getRange('D5').formulas=[[`=COUNTIFS(E8:E${end},"待校对")`]];
main.getRange('F5').formulas=[[`=COUNTIFS(E8:E${end},"保留原文")`]];
const rows=ordered.map(r=>[r.id,r.source_display,display(r.machine),display(r.human),r.status,r.notes,r.resource,r.key,r.source_sha256,r.resource_sha256,r.protected_tokens.map(display).join(' ')]);
table(main,rows,['条目 ID','英文原文','机翻初稿','人工定稿','校对状态','备注','资源文件','TEXT 键','源文本 SHA-256','源包 SHA-256','须保留控制符'],'IgnitionTranslation');
main.getRange(`A8:K${end}`).setNumberFormat('@');
main.getRange(`B8:D${end}`).format.wrapText=true;
main.getRange(`B8:D${end}`).format.verticalAlignment='top';
main.getRange(`C8:E${end}`).format.fill='#FFF4D6';
main.getRange(`E8:E${end}`).dataValidation={rule:{type:'list',values:['待机翻','待校对','已校对','保留原文']}};
main.getRange(`E8:E${end}`).conditionalFormats.add('containsText',{text:'待校对',format:{fill:'#FCE9C5',font:{color:'#815000'}}});
main.freezePanes.freezeColumns(1);
for(let i=0;i<n;i++){
  const lineCount=(s,width)=>s.split('\n').reduce((v,s)=>v+Math.max(1,Math.ceil([...s].reduce((a,c)=>a+(c.charCodeAt(0)>255?2:1),0)/width)),0);
  const lines=Math.max(lineCount(ordered[i].source_display,69),lineCount(display(ordered[i].machine),47),lineCount(display(ordered[i].human),47));
  main.getRangeByIndexes(i+7,0,1,11).format.rowHeight=Math.min(409,Math.max(29,lines*15+9));
  if(lines>26)main.getRangeByIndexes(i+7,5,1,1).values=[[ordered[i].notes||'长文本：可在编辑栏展开查看全文。']];
}

const hr=catalog.human_references;
base(refs,7+hr.length,7,'已有人工字幕参考','时间码来自剪辑后字幕轨；与游戏 TEXT 未逐条对齐，未自动写入人工定稿列。');
refs.getRange('A4').values=[['人工稿与原样式可编辑；条目身份和原时码须保留。回导保存参考页修改，不自动写入游戏。']];
widths(refs,[19,10,15,15,100,24,34]);
table(refs,hr.map(r=>[r.track,r.line,r.start,r.end,r.text,r.style,r.source_file]),['字幕轨','条目','开始','结束','人工稿','原样式','来源文件'],'IgnitionHumanReference');
refs.getRange(`E8:E${7+hr.length}`).format.wrapText=true;
refs.getRange(`E8:E${7+hr.length}`).format.verticalAlignment='top';
refs.getRange(`E8:F${7+hr.length}`).format.fill='#FFF4D6';
refs.freezePanes.freezeColumns(2);
for(let i=0;i<hr.length;i++) refs.getRangeByIndexes(i+7,0,1,7).format.rowHeight=Math.max(29,(Math.ceil(hr[i].text.length/52)+hr[i].text.split('\n').length-1)*17+8);

const rs=catalog.resources.filter(r=>r.language==='en');
base(inventory,7+rs.length,7,'提取核对',`翻译范围：${rs.length} 份英文 TEXT 资源（34 STZ + 独立 DAT）；另有图片文字、脚本文字待专项核对。`);
widths(inventory,[33,13,16,14,20,67,48]);
inventory.getRange('A5:F5').values=[['英文容器',rs.length,'英文 TEXT',n,'全包校验',catalog.counts.containers_verified]];
inventory.getRange('A6:F6').values=[['英文去重',catalog.counts.unique_english_strings,'重定位字段',catalog.counts.relocation_fields_verified,'人工字幕参考',hr.length]];
if(catalog.machine_report?.providers)inventory.getRange('A4').values=[['机翻初稿：'+Object.entries(catalog.machine_report.providers).map(([name,count])=>`${name.startsWith('Google')?'Google':name.includes('contextual')?'Codex 语境修正':'Codex 补译/控制符'} ${count}`).join('；')+'；均需校对。']];
for(const sh of [main,inventory]) for(const cell of ['B5','D5','F5','B6','D6','F6']) sh.getRange(cell).setNumberFormat('#,##0"   "');
table(inventory,rs.map(r=>[r.file,r.language,r.text_count,r.font_count,r.texture_bytes,r.sha256,r.chunk_tags.join(', ')]),['资源文件','语种','TEXT 条数','字体数','纹理字节数','源包 SHA-256','解析分段'],'IgnitionExtractionInventory');
inventory.getRange(`C8:E${7+rs.length}`).setNumberFormat('#,##0');
inventory.freezePanes.freezeColumns(1);

const previews=[['游戏汉化表','A1:E11','main'],['已有人工字幕','A1:E10','human'],['提取核对','A1:E12','inventory']];
if(assetAudit){
 inventory.getRange('A3').values=[['35 份英文 TEXT 已完整提取；图片/脚本/视频候选见后续页。候选译文仅保存供校对，不自动写入游戏。']];
 let sheetIndex=0;
 for(const [name,sourceEntries] of Object.entries(assetAudit.review_sheets)){
  const entries=[...sourceEntries].sort((a,b)=>{
   if(name==='图片英文核对'){
    const rank=['待校对','需人工转写','待核对','已校对','保留原图','不翻译'];
    return rank.indexOf(a.status)-rank.indexOf(b.status);
   }
   const rank=s=>s.startsWith('脚本界面')?0:s.startsWith('与原生')?1:s.startsWith('存档')?2:s.startsWith('开发')?3:4;
   return rank(a.notes)-rank(b.notes);
  });
  const sh=wb.worksheets.add(name),end=entries.length+7;
  const note=name==='视频英文核对'
   ? `${entries.length} 处视频英文；45 段视频已按 2 fps 抽帧 OCR，闪现文字仍待查；译文尚未写回视频。`
   : `${entries.length} 条英文候选；此页译文仅供后续图片重绘/脚本适配，当前不自动写入游戏。`;
  base(sh,end,11,name,note);
  widths(sh,[41,66,43,43,17,60,47,36,67,67,62]);
  sh.getRange('A4').values=[['原文、ID、资源位置和散列不可更改；OCR 错字与磨损缺文请在备注中说明。']];
  table(sh,entries.map(r=>[r.id,r.source_display,r.machine,r.human,r.status,r.notes,r.resource,r.key,r.source_sha256,r.resource_sha256,r.detail]),
   ['条目 ID','英文原文 / OCR','翻译初稿','人工定稿','处理状态','备注','资源文件','位置 / 图像键','源文本 SHA-256','源包 SHA-256','关联 / 图像路径'],`IgnitionAssetReview${++sheetIndex}`);
  sh.getRange(`A8:K${end}`).setNumberFormat('@');
  sh.getRange(`B8:F${end}`).format.wrapText=true;
  sh.getRange(`B8:F${end}`).format.verticalAlignment='top';
  sh.getRange(`C8:F${end}`).format.fill='#FFF4D6';
  sh.getRange(`E8:E${end}`).dataValidation={rule:{type:'list',values:['待核对','待校对','已校对','保留原图','需人工转写','不翻译','未证实可见']}};
  sh.freezePanes.freezeColumns(1);
  const lines=(text,width)=>text.split('\n').reduce((n,line)=>n+Math.max(1,Math.ceil([...line].reduce((sum,c)=>sum+(c.charCodeAt(0)>255?2:1),0)/width)),0);
  entries.forEach((r,i)=>sh.getRangeByIndexes(i+7,0,1,11).format.rowHeight=Math.min(409,Math.max(48,Math.max(lines(r.source_display,63),lines(r.machine,40),lines(r.human,40),lines(r.notes,56))*15+16)));
  previews.push([name,'A1:F10',`asset-${sheetIndex}`]);
  if(name==='视频英文核对')previews.push([name,'B11:F18','movie-tail']);
 }
 const files=wb.worksheets.add('全目录覆盖');
 const movieNote=assetAudit.movie_audit?'45 段视频已按 2 fps 抽帧 OCR；不宣称逐帧穷尽。':'视频烘焙文字仍待专项审查。';
 base(files,7+assetAudit.files.length,5,'全目录覆盖',`${assetAudit.counts.files} 个原始文件逐一记录 SHA-256；非英文包只核对，不翻译。${movieNote}`);
 widths(files,[77,12,20,67,43]);
 table(files,assetAudit.files.map(r=>[r.file,r.kind,r.bytes,r.sha256,r.coverage||(r.kind==='bik'?'视频文字待审查':r.kind==='sbn'?'原始字符串已扫描':r.kind==='stz'?'TEXT 已解析；英文图像已提取':'已清点并记录散列')]),
 ['资源路径','类型','字节数','源文件 SHA-256','覆盖说明'],'IgnitionAllFiles');
 files.getRange(`C8:C${7+assetAudit.files.length}`).setNumberFormat('#,##0');
 previews.push(['全目录覆盖','A1:E12','all-files']);
 if(assetAudit.movie_audit){
  const firstMovie=assetAudit.files.findIndex(r=>r.kind==='bik')+8;
  previews.push(['全目录覆盖',`A${firstMovie}:E${firstMovie+4}`,'movie-coverage']);
 }
}

wb.recalculate();
const verification=await wb.inspect({kind:'table',range:'游戏汉化表!A5:F10',include:'values,formulas',tableMaxRows:6,tableMaxCols:6,tableMaxCellChars:100,maxChars:1800});
console.log(verification.ndjson);
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:20},summary:'formula errors',maxChars:1200});
console.log(errors.ndjson);
for(const [sheetName,range,fn] of previews){
 const blob=await wb.render({sheetName,range,scale:1,format:'png'});
 await fs.writeFile(`${root}/artifacts/l10n-work/${fn}-preview.png`,new Uint8Array(await blob.arrayBuffer()));
}
const output=await SpreadsheetFile.exportXlsx(wb);
await output.save(destination);
await fs.rename(`${destination}.inspect.ndjson`,`${root}/artifacts/l10n-work/workbook-export.inspect.ndjson`);
await fs.writeFile(`${root}/artifacts/l10n-work/workbook-verification.json`,JSON.stringify({destination,englishRecords:n,humanReferenceRows:hr.length,containers:rs.length},null,2));
console.log(JSON.stringify({destination,rows:n,humanRows:hr.length}));
