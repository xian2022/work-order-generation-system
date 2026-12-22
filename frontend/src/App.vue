<template>
  <el-container class="app-shell">
    <el-aside width="200px" class="sidebar">
      <div class="brand">
        <div class="brand-title">加工单计算系统</div>
        <div class="brand-ver">v1.0.0 · 自用版</div>
      </div>
      <el-menu
        :default-active="$route.path"
        router
        background-color="#1d2433"
        text-color="#aab4c8"
        active-text-color="#5b9cff"
      >
        <el-menu-item index="/calc">
          <el-icon><EditPen /></el-icon><span>录入与计算</span>
        </el-menu-item>
        <el-menu-item index="/orders">
          <el-icon><Folder /></el-icon><span>单据中心</span>
        </el-menu-item>
        <el-menu-item index="/dict">
          <el-icon><Collection /></el-icon><span>数据字典</span>
        </el-menu-item>
        <el-menu-item index="/rules">
          <el-icon><Setting /></el-icon><span>规则台</span>
        </el-menu-item>
        <el-menu-item index="/formula-versions">
          <el-icon><Clock /></el-icon><span>公式版本</span>
        </el-menu-item>
        <el-menu-item index="/coeff-versions">
          <el-icon><Coin /></el-icon><span>系数版本</span>
        </el-menu-item>
      </el-menu>
      <div class="sidebar-foot">规则引擎运行于本地后端</div>
    </el-aside>
    <el-main class="main">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup lang="ts">
import { EditPen, Folder, Collection, Setting, Clock, Coin } from '@element-plus/icons-vue'
</script>

<style>
* { box-sizing: border-box; }
html, body, #app { height: 100%; margin: 0; }
body { font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; }
.app-shell { height: 100%; }
.sidebar { background: #1d2433; display: flex; flex-direction: column; }
.brand { padding: 22px 18px 18px; border-bottom: 1px solid #2b3446; }
.brand-title { color: #e8edf5; font-size: 16px; font-weight: 600; letter-spacing: .5px; }
.brand-ver { color: #6f7d96; font-size: 12px; margin-top: 6px; }
.sidebar .el-menu { border-right: none; flex: 1; }
.sidebar-foot { color: #566178; font-size: 11px; padding: 16px 18px; }
.main { background: #f4f6fa; padding: 22px 26px; overflow: auto; }
.page-title { font-size: 20px; font-weight: 600; color: #1f2733; margin: 0 0 4px; }
.page-desc { color: #8a94a6; font-size: 13px; margin: 0 0 20px; }
.card { background: #fff; border-radius: 10px; padding: 20px; box-shadow: 0 1px 4px rgba(20,30,50,.06); margin-bottom: 18px; }
/* 保存成功提示里的完整路径需要换行显示 */
.save-ok-box .el-message-box__message { white-space: pre-wrap; word-break: break-all; font-size: 13px; }
</style>
