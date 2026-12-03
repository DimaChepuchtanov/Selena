export const guestKey='selena-shop-v1';
export function normalizeGuest(items){
 const result=new Map();
 for(const item of Array.isArray(items)?items:[]){
  if(!item||typeof item.id!=='string'||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(item.id)||!Number.isSafeInteger(item.quantity)||item.quantity<1)continue;
  const id=item.id.toLowerCase();const quantity=Math.min(10000,(result.get(id)?.quantity||0)+item.quantity);
  result.set(id,{...item,id,quantity,selected:item.selected!==false});
 }
 return [...result.values()].slice(0,100);
}
export function guestAdd(items,p,n){
 if(!Number.isSafeInteger(n)||n<1||!p?.stock)return items;
 const id=String(p.id).toLowerCase(),old=items.find(i=>i.id===id);
 return normalizeGuest([...items.filter(i=>i.id!==id),{id,name:p.name,price:p.price,image:p.images?.[0],stock:p.stock,selected:old?.selected!==false,quantity:Math.min(10000,p.stock,(old?.quantity||0)+n),available:true}]);
}
export const cartTotal=items=>items.reduce((n,i)=>n+(i.available===false?0:Number(i.price)*i.quantity),0);

export const selectedItems=items=>items.filter(i=>i.available!==false&&i.selected!==false);
export const selectedTotal=items=>cartTotal(selectedItems(items));
export const cartPayload=items=>items.map(({id,quantity,selected})=>({id,quantity,selected:selected!==false}));
export function cartChanges(before,after){
 const old=new Map(before.map(i=>[i.id,i]));
 return after.some(i=>old.has(i.id)&&(old.get(i.id).price!==i.price||old.get(i.id).stock!==i.stock||old.get(i.id).available!==i.available));
}

// Apply a pending selection without changing quantity, price or the authoritative array.
export function applySelection(items,ids,selected){
 const chosen=new Set(ids);
 return items.map(i=>chosen.has(i.id)?{...i,selected}:i);
}
