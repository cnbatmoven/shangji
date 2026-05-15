import React from 'react';
import ReactDOM from 'react-dom/client';
import { ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import App from './App';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: '#b45d4c',
          colorInfo: '#7b6f62',
          colorSuccess: '#4f8068',
          colorWarning: '#d69a35',
          colorError: '#b9473f',
          colorText: '#2f2925',
          colorTextSecondary: '#756960',
          colorBgLayout: '#f8f2ee',
          colorBgContainer: '#fffdfb',
          colorBorder: '#eadbd2',
          colorBorderSecondary: '#f0e5de',
          borderRadius: 6,
          fontFamily:
            '-apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif',
        },
        components: {
          Button: {
            primaryShadow: '0 6px 14px rgba(180, 93, 76, 0.18)',
          },
          Card: {
            colorBgContainer: '#fffdfb',
          },
          Layout: {
            bodyBg: '#f8f2ee',
            headerBg: '#fffdfb',
            siderBg: '#fffdfb',
          },
          Menu: {
            itemSelectedBg: '#f6e3dc',
            itemSelectedColor: '#9f4d40',
            itemHoverBg: '#fbeee8',
            itemHoverColor: '#9f4d40',
          },
          Table: {
            headerBg: '#fbf1eb',
            headerColor: '#4a3d35',
            rowHoverBg: '#fff7f2',
            borderColor: '#eadbd2',
          },
          Tag: {
            defaultBg: '#fbf1eb',
            defaultColor: '#6d5e55',
          },
        },
      }}
    >
      <App />
    </ConfigProvider>
  </React.StrictMode>,
);
