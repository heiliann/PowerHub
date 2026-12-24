import {defineConfig} from "vite"
import tailwind from "@tailwindcss/vite"
const target=process.env.API_TARGET||"http://127.0.0.1:8000"
export default defineConfig({plugins:[tailwind()],server:{proxy:{"/api":target,"/ws":{target,ws:true}}}})
