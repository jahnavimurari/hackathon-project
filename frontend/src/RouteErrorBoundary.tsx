import { Component, type ErrorInfo, type ReactNode } from 'react';

type Props = { children: ReactNode; resetKey?: string };
type State = { failed: boolean };

export default class RouteErrorBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidUpdate(prevProps: Props) {
    if (this.state.failed && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ failed: false });
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Foundwise page render failed:', error, info.componentStack);
  }

  render() {
    if (this.state.failed) {
      return (
        <section className="route-fallback" role="alert">
          <span className="route-fallback-icon"><span>!</span></span>
          <p className="eyebrow">PAGE RECOVERY</p>
          <h1>We couldn’t load this page.</h1>
          <p>Refresh the page to try again. Your reports and account are still saved.</p>
          <button className="btn primary" onClick={() => window.location.reload()}>Refresh page</button>
        </section>
      );
    }

    return this.props.children;
  }
}
