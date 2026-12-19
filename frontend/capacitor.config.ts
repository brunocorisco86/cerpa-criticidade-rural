// Configuração pronta para empacotar o mesmo build PWA em app Android/iOS via Capacitor.
// Para ativar: npm install @capacitor/core @capacitor/cli @capacitor/android @capacitor/ios
//              npx cap init "CERPA Rural" "br.com.cerpa.criticidade" --web-dir dist
const config = {
  appId: "br.com.cerpa.criticidade",
  appName: "CERPA Rural",
  webDir: "dist",
  server: {
    androidScheme: "https"
  },
  plugins: {
    SplashScreen: {
      launchShowDuration: 1500,
      backgroundColor: "#0f766e"
    }
  }
};

export default config;
