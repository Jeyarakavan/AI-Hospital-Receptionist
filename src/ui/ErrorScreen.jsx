import { Component } from 'react'
import { Alert, Button } from './kit'

/** Keeps a fault in one screen from leaving a blank page. */
export default class ErrorScreen extends Component {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="mx-auto max-w-lg p-8">
        <Alert tone="bad" title="This screen stopped working" action={<Button small look="secondary" onClick={() => window.location.reload()}>Reload</Button>}>
          Anything you already saved is safe. Reload the page to continue.
        </Alert>
      </div>
    )
  }
}
