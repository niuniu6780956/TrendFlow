import React from "react";
import { createRoot } from "react-dom/client";
import { App } from "./studio";
import "./style.css";
class Boundary extends React.Component<
  { children: React.ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <div className="empty">
        <h1>页面数据暂时无法显示</h1>
        <p>生产任务不会因为页面错误而重新启动。</p>
        <button onClick={() => location.reload()}>重新加载工作台</button>
      </div>
    ) : (
      this.props.children
    );
  }
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Boundary>
      <App />
    </Boundary>
  </React.StrictMode>,
);
