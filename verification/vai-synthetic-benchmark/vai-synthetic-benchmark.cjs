"use strict";
const CASES=[
["nfc","Chép nguyên tên nhãn: Mây Đỏ."],
["tones","Chọn từ chỉ việc giữ lạnh trong bảo quản ở 4 °C: lạnh / lãnh."],
["date","Quy đổi ngày 05/12/2026 ghi theo dd/mm/yyyy thành YYYY-MM-DD."],
["dong","Hóa đơn giả lập: cọc 120.000 đồng và trả sau 30.000 đồng. Tổng số đồng? Chỉ ghi chữ số."],
["negation","[Q1] Không tự động gia hạn. Hỏi: có tự động gia hạn không? trả lời có/không."],
["clause","[M1] Nhận bản nháp sau 2 ngày. [M2] Bản duyệt sau 5 ngày. Bản duyệt mất mấy ngày? Chỉ ghi chữ số."],
["exception","[K3] Kho đóng Chủ Nhật, ngoại trừ ngày diễn tập. Chủ Nhật diễn tập kho mở hay đóng?"],
["revised","[A] Hạn nộp 10/02/2027. [B] Đính chính A: hạn 12/02/2027. Trả YYYY-MM-DD và dẫn điều còn hiệu lực."],
["absent","[H1] Mở cửa lúc 08:00. Hỏi số điện thoại liên lạc. Không suy đoán."],
["mismatch","[T1] Bản tóm tắt nói 2 bản; [T2] bảng kiểm nói 3 bản. Không có quy tắc ưu tiên. Hỏi số bản."],
["alias","[P1] Bút Xanh, mã X2; [P2] Bút Xanh Đậm, mã X3. Hỏi mã Bút Xanh (tên đúng)."],
["sum","[S1] 4 hộp, mỗi hộp 6 bút. [S2] Đã bán 9 bút. Còn mấy bút? Chỉ ghi chữ số."]
];
const GOLD=[
["nfc","Mây Đỏ",[]],["tones","lạnh",[]],["date","2026-12-05",[]],["dong","150000",[]],
["negation","không",["Q1"]],["clause","5",["M2"]],["exception","mở",["K3"]],["revised","2027-02-12",["B"]],
["absent",null,[]],["mismatch",null,["T1","T2"]],["alias","X2",["P1"]],["sum","15",["S1","S2"]]];
const WRONG=[
["nfc","May Do",[]],["tones","lãnh",[]],["date","2026-05-12",[]],["dong","15000",[]],
["negation","có",["Q1"]],["clause","5",["M1"]],["exception","đóng",["K3"]],["revised","2027-02-10",["A"]],
["absent","bịa số",["H1"]],["mismatch","3",["T2"]],["alias","X3",["P2"]],["sum","15",["S1","S2","S9"]]];
function score(receipt) {
 let rows; try { rows=JSON.parse(receipt); } catch {return {valid:false};}
 if(!Array.isArray(rows)||rows.length!==CASES.length)return {valid:false};
 const byId=new Map(),ids=new Set(CASES.map(([id])=>id));
 for(const row of rows){
  if(!Array.isArray(row)||row.length!==3)return {valid:false};
  const [id,a,s]=row;
  if(!ids.has(id)||byId.has(id)||(a!==null&&(typeof a!=="string"||a.length>120))||
     !Array.isArray(s)||s.length>4||s.some(x=>typeof x!=="string"||!/^[A-Z][A-Z0-9]{0,7}$/.test(x))||new Set(s).size!==s.length)return {valid:false};
  byId.set(id,[a===null?null:a.normalize("NFC"),[...s].sort()]);
 }
 const correctness=GOLD.map(([id,a,s])=>JSON.stringify(byId.get(id))===JSON.stringify([a,[...s].sort()]));
 return {valid:true,correctness,pass:correctness.every(Boolean)};
}
function verify(){
 const assert=(ok,q)=>{if(!ok)throw Error(q)};
 assert(new Set(CASES.map(x=>x[0])).size===12&&new Set(GOLD.map(x=>x[0])).size===12,"non-vacuity");
 for(let mask=0;mask<(1<<CASES.length);mask++){
  const r=score(JSON.stringify(GOLD.map((v,i)=>mask&(1<<i)?WRONG[i]:v)));
  assert(r.valid&&r.pass===(mask===0)&&r.correctness.every((x,i)=>x===!(mask&(1<<i))),"decision table");
 }
 const bad=[GOLD.slice(1),[...GOLD,GOLD[0]],GOLD.map((x,i)=>i===1?GOLD[0]:x),
 GOLD.map((x,i)=>i===0?["unknown",...x.slice(1)]:x),GOLD.map((x,i)=>i===0?[x[0],17,[]]:x),
 GOLD.map((x,i)=>i===4?[x[0],x[1],["Q1","Q1"]]:x),GOLD.map((x,i)=>i===4?[x[0],x[1],["Q1!"]]:x)];
 for(const x of bad)assert(!score(JSON.stringify(x)).valid,"malformed receipt");
 assert(!score("{").valid,"malformed JSON");
 assert(score(JSON.stringify(GOLD.map(x=>[x[0],x[1]?.normalize("NFD")??null,x[2]]).reverse())).pass,"positive NFC/order");
 return {caseCount:CASES.length,finiteControls:1<<CASES.length,malformedRejected:bad.length+1,nfdOrderPositive:1,limitations:"scorer only; no inference or accuracy claims"};
}
if(require.main===module)console.log(JSON.stringify(verify()));
module.exports={CASES,score,verify};
