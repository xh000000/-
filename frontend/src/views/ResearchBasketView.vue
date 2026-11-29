<template>
  <PageContainer title="研报素材篮">
    <template #actions>
      <el-button @click="router.push({ name:'weeklyCharts' })">周报图表组</el-button>
      <el-button @click="router.push({ name:'commodityResearch' })">品种研究</el-button>
    </template>
    <ResearchBasket embedded />
  </PageContainer>
</template>

<script setup>
import { useRouter } from 'vue-router';
import PageContainer from '../components/PageContainer.vue';
import ResearchBasket from '../components/ResearchBasket.vue';

const router = useRouter();
</script>
