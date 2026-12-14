/**
 * Sample a vertically monotone image warp at shared strip boundaries.
 * Each node describes the center x, y and full width at a source row.
 * Inverse scan conversion writes each destination pixel row once. This
 * prevents dark overlaps and hairline gaps on translucent textures.
 */
export function stripMesh(count, profile) {
  if (!Number.isInteger(count) || count < 1) throw new RangeError('Invalid strip count');
  const nodes = Array.from({length: count + 1}, (_, i) => profile(i / count));
  nodes.forEach(({x,y,width},i) => {
    if (![x,y,width].every(Number.isFinite) || width <= 0 || (i && y <= nodes[i-1].y)) {
      throw new RangeError('Expected finite, increasing row positions with positive widths');
    }
  });
  function point(u,v) {
    const t = Math.max(0,Math.min(1,v))*count;
    const i = Math.min(count-1,Math.floor(t));
    const f = t-i, a = nodes[i], b = nodes[i+1];
    const width = a.width + (b.width-a.width)*f;
    return [a.x + (b.x-a.x)*f + (u-.5)*width, a.y+(b.y-a.y)*f];
  }
  function paint(ctx,image,scale=1) {
    if (!Number.isFinite(scale) || scale <= 0) throw new RangeError('Invalid raster scale');
    const step = image.height/count;
    for (let i=0;i<count;i++) {
      const a=nodes[i], b=nodes[i+1], h=(b.y-a.y)*scale;
      const bottom=Math.ceil(b.y*scale-.5);
      for(let row=Math.ceil(a.y*scale-.5); row<bottom; row++) {
        const v=(row+.5-a.y*scale)/h;
        const width=(a.width+(b.width-a.width)*v)*scale;
        const left=(a.x+(b.x-a.x)*v)*scale-width*.5;
        const srcHeight=step/h;
        const srcY=Math.max(0,Math.min(image.height-srcHeight, (i+v)*step-srcHeight*.5));
        ctx.drawImage(image,0,srcY,image.width,srcHeight,left,row,width,1);
      }
    }
  }
  return {point,paint};
}
