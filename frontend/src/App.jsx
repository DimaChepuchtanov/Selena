import { BrowserRouter, Link, Route, Routes } from 'react-router';
import { AuthProvider } from './context/AuthContext';
import { ProtectedRoute, GuestRoute } from './components/AuthRoutes';
import { ShopProvider } from './context/ShopContext';
import { ShopDrawer } from './components/ShopDrawer';
import { CartPage } from './pages/CartPage';
import { CheckoutPage, OrderSuccessPage } from './pages/CheckoutPage';
import { HomePage } from './pages/HomePage';
import { CatalogPage } from './pages/CatalogPage';
import { ProductPage } from './pages/ProductPage';
import { AuthPage } from './pages/AuthPage';
import { AdminOrdersPage } from './pages/AdminOrdersPage';
import { ProfilePage } from './pages/ProfilePage';
import { AdminLayout, AdminProductsPage, AdminCatalogsPage, AdminProductEditor } from './pages/AdminPage';

export default function App(){return <BrowserRouter><AuthProvider><ShopProvider><Routes>
  <Route path="/" element={<HomePage/>}/>
  <Route path="/cart" element={<CartPage/>}/>
  <Route path="/checkout" element={<ProtectedRoute><CheckoutPage/></ProtectedRoute>}/>
  <Route path="/order-success/:id" element={<ProtectedRoute><OrderSuccessPage/></ProtectedRoute>}/>
  <Route path="/catalog" element={<CatalogPage/>}/>
  <Route path="/catalog/" element={<CatalogPage/>}/>
  <Route path="/catalog.html" element={<CatalogPage/>}/>
  <Route path="/product/:id" element={<ProductPage/>}/>
  <Route path="/product.html" element={<ProductPage legacy/>}/>
  <Route path="/auth" element={<GuestRoute><AuthPage/></GuestRoute>}/>
  <Route path="/reg" element={<GuestRoute><AuthPage initialTab="register"/></GuestRoute>}/>
  <Route path="/profile" element={<ProtectedRoute><ProfilePage/></ProtectedRoute>}/>
  <Route path="/manage" element={<ProtectedRoute admin><AdminLayout/></ProtectedRoute>}>
    <Route index element={<AdminProductsPage/>}/>
    <Route path="catalogs" element={<AdminCatalogsPage/>}/>
    <Route path="orders" element={<AdminOrdersPage/>}/>
    <Route path="products/new" element={<AdminProductEditor/>}/>
    <Route path="products/:id/edit" element={<AdminProductEditor/>}/>
  </Route>
  <Route path="*" element={<main className="sz-404"><h1>Страница не найдена</h1><Link to="/">На главную →</Link></main>}/>
</Routes><ShopDrawer/></ShopProvider></AuthProvider></BrowserRouter>}
