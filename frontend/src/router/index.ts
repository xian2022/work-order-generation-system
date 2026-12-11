import { createRouter, createWebHashHistory } from 'vue-router'
import CalcView from '../views/CalcView.vue'
import OrdersView from '../views/OrdersView.vue'
import DictView from '../views/DictView.vue'
import RulesView from '../views/RulesView.vue'
import FormulaVersionsView from '../views/FormulaVersionsView.vue'
import CoeffVersionsView from '../views/CoeffVersionsView.vue'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: '/calc' },
    { path: '/calc', name: 'calc', component: CalcView, meta: { title: '录入与计算' } },
    { path: '/orders', name: 'orders', component: OrdersView, meta: { title: '单据中心' } },
    { path: '/dict', name: 'dict', component: DictView, meta: { title: '数据字典' } },
    { path: '/rules', name: 'rules', component: RulesView, meta: { title: '规则台' } },
    { path: '/formula-versions', name: 'formula-versions', component: FormulaVersionsView, meta: { title: '公式版本管理' } },
    { path: '/coeff-versions', name: 'coeff-versions', component: CoeffVersionsView, meta: { title: '系数版本管理' } },
  ],
})

export default router
