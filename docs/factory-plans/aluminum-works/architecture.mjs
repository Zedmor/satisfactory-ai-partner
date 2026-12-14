import fs from 'node:fs';
import {FontLoader} from 'three/addons/loaders/FontLoader.js';
import {TextGeometry} from 'three/addons/geometries/TextGeometry.js';
const font = new FontLoader().parse(JSON.parse(fs.readFileSync(new URL('./node_modules/three/examples/fonts/helvetiker_bold.typeface.json', import.meta.url))));
export function dressHall(g, {box, rod, queue}) {
  // Local X runs east. The north elevation at y=0 faces the service street.
  const beam=(a,b,w=.28,mat='frame',depth=w)=>rod(g,a,b,w,mat,true,depth);
  const plate=(x,y,z,w,d,h,mat)=>box(g,x,y,z,w,d,h,mat);
  function sign(text,x,z,size) {
    const letters=new TextGeometry(text,{font,size,depth:.025,curveSegments:2});
    letters.deleteAttribute('uv');
    letters.computeBoundingBox();
    const width=letters.boundingBox.max.x;
    letters.rotateY(Math.PI);
    letters.translate(x+width/2,z,-.72);
    queue(g,'light',letters);
    plate(x,-.54,z+size*.42,width+2,.27,size*1.65,'frame');
  }
  // Replace two strips of the standard roof with north-facing daylight monitors.
  for(let x=0;x<104;x+=8) for(let y=0;y<56;y+=8){
    const monitor=x>=8 && x<96 && (y===8 || y===32);
    if(!monitor){plate(x+4,y+4,16.5,7.99,7.99,1,'roof'); continue;}
    plate(x+4,y,19,7.98,.19,4,'window');
    for(const dx of [0,4])plate(x+dx,y-.12,19,.13,.2,4,'frame');
    beam([x+4,y,21],[x+4,y+8,17],7.99,'metal',.28);
    for(const end of [8,96])if(x===end || x+8===end){
      for(let j=0;j<8;j++){const rise=4-(j+.5)*.5;plate(end,y+j+.5,17+rise/2,.2,1,rise,'metal');}
    }
  }
  for(const y of [-.32,56.32]){
    for(let x=0;x<=168;x+=8){
      // A column at the module boundary preserves the middle of each belt opening.
      const top=x<=104?16:11.8;
      plate(x,y,top/2,.36,.46,top,'frame');
    }
    for(const [lo,hi,z] of [[0,104,16],[104,168,11.8],[0,168,8]]){
      plate((lo+hi)/2,y,z,hi-lo,.48,.38,'frame');
    }
    // Braced wet-end bays lie outside the modeled machine and socket envelopes.
    for(const x of [136,152]){
      beam([x,y,1],[x+8,y,7.8]);beam([x,y,7.8],[x+8,y,1]);
    }
  }
  for(const [x,text] of [[24,'01   RECEIVING'],[76,'02   DRY PROCESS'],[141,'03   REFINING']])
    sign(text,x,9.5,1.15);
  // Canopy over the four inward ore feeds. Brackets connect to the wall above the ports.
  for(let x=0;x<32;x+=8){
    plate(x+4,-2.5,7.9,7.99,5,.28,'metal');
    beam([x+.25,0,5],[x+.25,-4.75,7.7],.22);
    plate(x+4,-5,7.8,8,.24,.4,'machine');
  }
  // Cantilevered gallery along closed dry-process panels. Ladder opens onto its end.
  for(let x=72;x<96;x+=4){
    plate(x+2,-1.25,4,x===72?4:3.99,2.4,.28,'metal');
    beam([x,0,2.5],[x,-2.35,3.9],.16);
    plate(x,-2.4,4.55,.12,.12,1.1,'machine');
  }
  for(const z of [4.6,5.1])beam([72,-2.4,z],[96,-2.4,z],.10,'machine');
  for(const x of [72,96]){
    for(const rail of (x===96?[[-2.35,-1.8],[-.5,-.1]]:[[-2.35,-.1]]))
      beam([x,rail[0],5.1],[x,rail[1],5.1],.10,'machine');
  }
  for(const y of [-1.7,-.6])beam([96.2,y,0],[96.2,y,5.15],.09,'machine');
  for(let z=.3;z<4;z+=.32)beam([96.2,-1.7,z],[96.2,-.6,z],.08,'metal');
  // Service-strip deck ends at the street, keeping its carriageway free.
  for(let x=72;x<104;x+=8)plate(x+4,-4,-.5,7.99,8,1,'concrete');
}
