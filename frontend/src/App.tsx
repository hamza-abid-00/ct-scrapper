import { Layout, Menu } from "antd";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import {
  AppstoreOutlined,
  ClockCircleOutlined,
  BellOutlined,
  EyeInvisibleOutlined,
  CloudDownloadOutlined,
} from "@ant-design/icons";

import ProductsPage from "./pages/ProductsPage";
import HiddenSkusPage from "./pages/HiddenSkusPage";
import CronPage from "./pages/CronPage";
import AlertsPage from "./pages/AlertsPage";
import ScraperRunsPage from "./pages/ScraperRunsPage";

const { Header, Sider, Content } = Layout;

const items = [
  { key: "/", icon: <AppstoreOutlined />, label: <Link to="/">Products</Link> },
  { key: "/hidden", icon: <EyeInvisibleOutlined />, label: <Link to="/hidden">Hidden SKUs</Link> },
  { key: "/cron", icon: <ClockCircleOutlined />, label: <Link to="/cron">Schedules</Link> },
  { key: "/scraper", icon: <CloudDownloadOutlined />, label: <Link to="/scraper">Scrape Runs</Link> },
  { key: "/alerts", icon: <BellOutlined />, label: <Link to="/alerts">Price Alerts</Link> },
];

export default function App() {
  const location = useLocation();
  const activeKey =
    items.find((i) => i.key !== "/" && location.pathname.startsWith(i.key))?.key || "/";

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header className="brand-bar">
        <span className="triangle" />
        <h1>Canadian Tire — Scraper & Price Monitor</h1>
      </Header>
      <Layout>
        <Sider width={220} theme="light" breakpoint="lg" collapsedWidth={56}>
          <Menu mode="inline" selectedKeys={[activeKey]} items={items} style={{ height: "100%" }} />
        </Sider>
        <Content>
          <Routes>
            <Route path="/" element={<ProductsPage />} />
            <Route path="/hidden" element={<HiddenSkusPage />} />
            <Route path="/cron" element={<CronPage />} />
            <Route path="/scraper" element={<ScraperRunsPage />} />
            <Route path="/alerts" element={<AlertsPage />} />
          </Routes>
        </Content>
      </Layout>
    </Layout>
  );
}
