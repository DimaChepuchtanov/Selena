import {test} from 'node:test';
import assert from 'node:assert/strict';
import {safeNext, loginPath, sessionState, sessionFailure, isAdmin} from '../src/utils/authRoutes.js';

test('preserves valid profile and management deep links', () => {
  for (const path of ['/','/profile','/profile/','/cart','/checkout','/order-success/12345678-1234-1234-1234-123456789abc','/catalog?category=art#top','/manage/products/new','/manage/products/123/edit','/product/abc','/product.html?slug=abc']) assert.equal(safeNext(path),path);
});
test('rejects external, malformed, server and recursive destinations', () => {
  for (const path of [null,'','https://evil.example','//evil.example','/\\evil.example','/\n/evil.example','/auth','/reg?tab=register','/api/me/','/user/logout/','/manage/../auth','/%2f%2fevil.example','/not-found']) assert.equal(safeNext(path),'/profile',String(path));
});
test('preserves original route including query and fragment through login', () => {
  const url = new URL(loginPath({pathname:'/manage/products/new',search:'?a=1',hash:'#x'}),'https://selena.invalid');
  assert.equal(url.pathname,'/auth');
  assert.equal(url.searchParams.get('next'),'/manage/products/new?a=1#x');
});
test('only verified session data produces authenticated state', () => {
  const user={uuid:'123',email:'test@example.com',role:'Пользователь',role_code:'user'};
  assert.deepEqual(sessionState(user),{status:'authenticated',user,error:''});
  for (const bad of [null,{}, {uuid:'123'}, {uuid:'',email:'a'}]) assert.throws(()=>sessionState(bad));
});
test('unauthorized session differs from unavailable backend', () => {
  for (const status of [401,403]) assert.equal(sessionFailure({status}).status,'guest');
  for (const error of [{status:404},{status:500},new TypeError('Network failed')]) assert.equal(sessionFailure(error).status,'error');
});
test('only the administrator code grants access regardless of the role label', () => {
  assert.equal(isAdmin({role_code:'admin',role:'Administrator'}),true);
  for (const user of [null, {}, {role:'Администратор'}, {role:'admin'}, {role_code:'user',role:'Администратор'}]) {
    assert.equal(isAdmin(user),false);
  }
});
