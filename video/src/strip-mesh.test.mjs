import test from "node:test";
import assert from "node:assert/strict";
import {stripMesh} from "./strip-mesh.mjs";

test("adjacent bands rasterize every output row exactly once", () => {
  const mesh=stripMesh(64,v=>({x:100+20*v,y:14+226*v**1.2,width:70+40*Math.sin(Math.PI*v)}));
  const image={width:256,height:256};
  const rows=[];
  mesh.paint({drawImage(img,x,y,w,h,dx,dy,dw,dh){
    assert.equal(img,image);
    assert.ok(y>=0 && y+h<=256);
    assert.equal(dh,1);
    rows.push(dy);
  }},image,3);
  assert.deepEqual(rows,Array.from({length:678},(_,j)=>42+j));
});

test("attachment points follow the same interpolated surface as the image",()=>{
  const m=stripMesh(2,v=>({x:40+20*v,y:v*50,width:60-10*v}));
  assert.deepEqual(m.point(0,0),[10,0]);
  assert.deepEqual(m.point(.5,.25),[45,12.5]);
  assert.deepEqual(m.point(1,1),[85,50]);
  assert.throws(()=>stripMesh(2,v=>({x:0,y:1-v,width:4})),RangeError);
  assert.throws(()=>stripMesh(0,()=>{}),RangeError);
});
