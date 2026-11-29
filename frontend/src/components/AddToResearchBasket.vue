<template>
  <el-button :size="size" :disabled="!items.length" @click="addItems">{{ label }}</el-button>
</template>

<script setup>
import { computed } from 'vue';
import { ElMessage } from 'element-plus';
import { useResearchBasket } from '../utils/researchBasket';

const props = defineProps({ kind: { type:String, required:true }, snapshot: Object, snapshots: Array,
  label: { type:String, default:'加入素材篮' }, size: String });
const items = computed(() => props.snapshots || (props.snapshot ? [props.snapshot] : []));
const { add } = useResearchBasket();

function addItems() {
  try {
    const count = add(props.kind, items.value);
    ElMessage.success(count ? '已加入素材篮 ' + count + ' 项' : '素材篮已有这些内容');
  } catch (error) {
    ElMessage.error(error.message || '无法保存素材');
  }
}
</script>
