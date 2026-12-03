import {test} from 'node:test';
import assert from 'node:assert/strict';
import {normalizeGuest,guestAdd,cartTotal,selectedItems,selectedTotal,cartPayload,cartChanges,applySelection} from '../src/utils/cartState.js';
const id='a2345678-1234-1234-1234-123456789012';
test('guest cart merges repeated additions and respects stock',()=>{
 const p={id,price:100,stock:3,name:'Deck'};
 const items=guestAdd(guestAdd([],p,2),p,2);
 assert.equal(items.length,1);assert.equal(items[0].quantity,3);assert.equal(cartTotal(items),300);
});
test('guest cart ignores invalid ids and quantities and deduplicates',()=>{
 assert.deepEqual(normalizeGuest([{id:'invalid',quantity:1},{id,quantity:0},{id,quantity:1},{id:id.toUpperCase(),quantity:2}]).map(x=>x.quantity),[3]);
});
test('unavailable rows are excluded from total',()=>assert.equal(cartTotal([{quantity:2,price:100},{quantity:4,price:400,available:false}]),200));

test('selection excludes unavailable and unchecked items',()=>{
 const rows=[{id,quantity:2,price:100,selected:false},{id:'b',quantity:1,price:50,selected:true},{id:'c',quantity:5,price:100,selected:true,available:false}];
 assert.equal(selectedTotal(rows),50);assert.deepEqual(selectedItems(rows).map(x=>x.id),['b']);
 assert.equal(cartTotal(rows),250);
});
test('guest selection persists and quote only sends IDs, quantity and selection',()=>{
 const items=normalizeGuest([{id,quantity:2,price:999,selected:false}]);
 assert.deepEqual(cartPayload(items),[{id,quantity:2,selected:false}]);
 assert.equal(guestAdd(items,{id,name:'Deck',price:100,stock:4},1)[0].selected,false);
});
test('cart notices detect changed prices and stock but not selection',()=>{
 const before=[{id,price:100,stock:3,available:true,selected:true}];
 assert.equal(cartChanges(before,[{...before[0],selected:false}]),false);
 assert.equal(cartChanges(before,[{...before[0],price:120}]),true);
 assert.equal(cartChanges(before,[{...before[0],stock:0,available:false}]),true);
});

test('pending selection changes totals without mutating confirmed cart; dropping overlay restores choice',()=>{
 const before=[{id,quantity:2,price:100,selected:true,available:true},{id:'other',quantity:1,price:50,selected:true,available:true}];
 const after=applySelection(before,[id],false);
 assert.equal(selectedTotal(after),50);assert.equal(selectedTotal(before),250);
 assert.equal(after[0].quantity,2);assert.equal(after[0].price,100);
 assert.equal(before[0].selected,true);assert.equal(after[1],before[1]);
 assert.equal(selectedTotal(applySelection(after,[id,'other'],true)),250);
});
