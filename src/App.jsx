import { ConfigProvider, theme } from "antd";
import KycPortal from "./kyc/KycPortal";

function App() {
  return (
    <ConfigProvider
      theme={{
        algorithm: theme.compactAlgorithm,
        components: {
          Layout: {
            headerColor: "#ffffff",
          },
        },
        token: {
          colorPrimary: "#1677ff",
          colorBgLayout: "#f5f5f5",
          colorBgContainer: "#ffffff",
          colorText: "rgba(0, 0, 0, 0.88)",
          colorTextSecondary: "rgba(0, 0, 0, 0.65)",
          colorBorder: "#d9d9d9",
          colorError: "#b42318",
          colorErrorBg: "#fff7f6",
          colorErrorBorder: "#ffd3cc",
          borderRadius: 6,
          controlHeight: 28,
          controlHeightLG: 40,
          controlHeightSM: 20,
          fontFamily:
            '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
          fontSize: 18, // Compact algorithm uses fontSizeSM as its base, yielding 16px text.
        },
      }}
    >
      <KycPortal />
    </ConfigProvider>
  );
}

export default App;
