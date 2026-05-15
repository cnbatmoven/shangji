import { useEffect, useState } from 'react';
import {
  BarChartOutlined,
  BellOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  FileSearchOutlined,
  FolderOpenOutlined,
  HistoryOutlined,
  HomeOutlined,
  ProjectOutlined,
  SafetyCertificateOutlined,
  StarOutlined,
  WechatOutlined,
} from '@ant-design/icons';
import { Layout, Menu, Typography } from 'antd';
import ArchivedTendersPage from './pages/ArchivedTendersPage';
import DashboardPage from './pages/DashboardPage';
import JobsPage from './pages/JobsPage';
import OpportunitiesPage from './pages/OpportunitiesPage';
import SchedulesPage from './pages/SchedulesPage';
import SourceUrlReviewsPage from './pages/SourceUrlReviewsPage';
import SourcesPage from './pages/SourcesPage';
import SubscriptionsPage from './pages/SubscriptionsPage';
import TendersPage from './pages/TendersPage';
import WorkbenchPage from './pages/WorkbenchPage';
import WechatMpPage from './pages/WechatMpPage';
import {
  buildNavigationUrl,
  isViewKey,
  readNavigationFromSearch,
  type AppViewKey,
  type NavigationOptions,
} from './navigation';

const { Header, Sider, Content } = Layout;
type NavigationMode = 'push' | 'replace';

const menuItems = [
  { key: 'workbench', icon: <HomeOutlined />, label: '工作台' },
  { key: 'tenders', icon: <FileSearchOutlined />, label: '商机库' },
  { key: 'tender-raw', icon: <DatabaseOutlined />, label: '全部入库' },
  { key: 'opportunities', icon: <ProjectOutlined />, label: '商机跟进' },
  { key: 'favorites', icon: <StarOutlined />, label: '收藏公告' },
  { key: 'archives', icon: <FolderOpenOutlined />, label: '归档公告' },
  { key: 'sources', icon: <DatabaseOutlined />, label: '数据源' },
  { key: 'source-reviews', icon: <SafetyCertificateOutlined />, label: '源链接审核' },
  { key: 'wechat-mp', icon: <WechatOutlined />, label: '微信公众号' },
  { key: 'jobs', icon: <HistoryOutlined />, label: '任务中心' },
  { key: 'schedules', icon: <ClockCircleOutlined />, label: '调度配置' },
  { key: 'subscriptions', icon: <BellOutlined />, label: '订阅规则' },
  { key: 'dashboard', icon: <BarChartOutlined />, label: '数据看板' },
];

export default function App() {
  const initialLocation = readNavigationFromLocation();
  const [activeKey, setActiveKey] = useState<AppViewKey>(initialLocation.key);
  const [navigationOptions, setNavigationOptions] = useState<NavigationOptions>(initialLocation.options);

  useEffect(() => {
    window.history.replaceState({ view: activeKey, options: navigationOptions }, '');
    const handlePopState = () => {
      const next = readNavigationFromLocation();
      setActiveKey(next.key);
      setNavigationOptions(next.options);
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const navigate = (key: string, options: NavigationOptions = {}, mode: NavigationMode = 'push') => {
    const nextKey = isViewKey(key) ? key : 'workbench';
    setActiveKey(nextKey);
    setNavigationOptions(options);
    const url = buildNavigationUrl(window.location.pathname, nextKey, options);
    if (mode === 'replace') {
      window.history.replaceState({ view: nextKey, options }, '', url);
      return;
    }
    window.history.pushState({ view: nextKey, options }, '', url);
  };

  return (
    <Layout className="app-shell">
      <Sider width={224} className="app-sider">
        <div className="brand">
          <div className="brand-mark">招</div>
          <div>
            <Typography.Text strong>招投标情报</Typography.Text>
            <Typography.Text type="secondary" className="brand-subtitle">
              Internal Platform
            </Typography.Text>
          </div>
        </div>
        <Menu
          mode="inline"
          selectedKeys={[activeKey]}
          items={menuItems}
          onClick={(item) => navigate(item.key)}
        />
      </Sider>
      <Layout>
        <Header className="app-header">
          <Typography.Title level={4} className="page-title">
            {menuItems.find((item) => item.key === activeKey)?.label}
          </Typography.Title>
        </Header>
        <Content className="app-content">
          {activeKey === 'workbench' && <WorkbenchPage onNavigate={navigate} />}
          {activeKey === 'tenders' && (
            <TendersPage
              key={`tenders-${navigationOptions.tenderPreset || 'all'}`}
              preset={navigationOptions.tenderPreset}
              initialQuery={navigationOptions.tenderQuery}
              detailId={navigationOptions.tenderId}
              onDetailChange={(tenderId) =>
                navigate('tenders', { ...navigationOptions, tenderId }, tenderId ? 'push' : 'replace')
              }
            />
          )}
          {activeKey === 'tender-raw' && (
            <TendersPage
              key="tender-raw"
              rawView
              initialQuery={navigationOptions.tenderQuery}
              detailId={navigationOptions.tenderId}
              onDetailChange={(tenderId) =>
                navigate('tender-raw', { ...navigationOptions, tenderId }, tenderId ? 'push' : 'replace')
              }
            />
          )}
          {activeKey === 'opportunities' && (
            <OpportunitiesPage
              initialQuery={navigationOptions.opportunityQuery}
              detailId={navigationOptions.opportunityId}
              onDetailChange={(opportunityId) =>
                navigate('opportunities', { ...navigationOptions, opportunityId }, opportunityId ? 'push' : 'replace')
              }
            />
          )}
          {activeKey === 'favorites' && (
            <TendersPage
              key="favorites"
              defaultFavoriteOnly
              favoriteView
              initialQuery={navigationOptions.tenderQuery}
              detailId={navigationOptions.tenderId}
              onDetailChange={(tenderId) =>
                navigate('favorites', { ...navigationOptions, tenderId }, tenderId ? 'push' : 'replace')
              }
            />
          )}
          {activeKey === 'archives' && <ArchivedTendersPage />}
          {activeKey === 'sources' && <SourcesPage filter={navigationOptions.sourceFilter} sourceId={navigationOptions.sourceId} />}
          {activeKey === 'source-reviews' && <SourceUrlReviewsPage />}
          {activeKey === 'wechat-mp' && <WechatMpPage />}
          {activeKey === 'jobs' && <JobsPage />}
          {activeKey === 'schedules' && <SchedulesPage />}
          {activeKey === 'subscriptions' && <SubscriptionsPage />}
          {activeKey === 'dashboard' && <DashboardPage onNavigate={navigate} />}
        </Content>
      </Layout>
    </Layout>
  );
}

function readNavigationFromLocation() {
  return readNavigationFromSearch(window.location.search);
}
