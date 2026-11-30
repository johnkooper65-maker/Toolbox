const LZ=require('lz-string');
const samples=["", "a", "hello hello hello", "{\"a\":1,\"b\":[1,2,3]}", "héllo wörld ✓ 日本語 😀 mixed", JSON.stringify({party:{_gold:1234,_items:{"1":3}},actors:{"@c":1,"@a":[null,{_name:"Eric",_level:5}]}}), "x".repeat(5000), Array.from({length:3000},(_,i)=>"item"+(i*7919%1000)).join(",")];
const out=samples.map(s=>({s, c:LZ.compressToBase64(s)}));
require('fs').writeFileSync('samples.json',JSON.stringify(out));
