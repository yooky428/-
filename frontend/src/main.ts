import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from '@/App.vue'
import { setRefreshHandler } from '@/api'
import router from '@/router'
import { installGuards } from '@/router/guards'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import '@/styles/index.css'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)

const theme = useThemeStore(pinia)
theme.init()

const auth = useAuthStore(pinia)
setRefreshHandler(() => auth.refresh())

installGuards(router)
app.use(router)
app.mount('#app')
