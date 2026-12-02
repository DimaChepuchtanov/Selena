import {test} from 'node:test';
import assert from 'node:assert/strict';
import {normalizeGuest,guestAdd,cartTotal} from '../src/utils/cartState.js';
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
