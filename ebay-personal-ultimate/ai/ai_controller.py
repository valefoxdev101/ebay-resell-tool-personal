"""AI Controller - Direct interface for AI to control the dropshipping system."""
import asyncio
import sys
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime
import json
from loguru import logger
from prompt_toolkit import prompt
from prompt_toolkit.history import FileHistory
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from rich.console import Console
from rich.table import Table
from rich.live import Live
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
import aiohttp

from .orchestrator import DropshippingOrchestrator
from .agents import MessagePriority
from .agents.base_agent import AgentMessage
from .utils import CredentialManager


class AIController:
    """AI-controlled interface for the dropshipping system."""
    
    def __init__(self):
        self.console = Console()
        self.orchestrator = None
        self.running = False
        self.command_history = FileHistory('.dropship_history')
        self.current_context = {}
        self.decision_log = []
        
        # Command mapping
        self.commands = {
            'start': self._start_system,
            'stop': self._stop_system,
            'status': self._show_status,
            'scan': self._trigger_scan,
            'budget': self._check_budget,
            'orders': self._check_orders,
            'analyze': self._analyze_opportunity,
            'decide': self._make_decision,
            'optimize': self._optimize_strategy,
            'report': self._generate_report,
            'help': self._show_help,
            'exit': self._exit_system
        }
        
    async def initialize(self):
        """Initialize the AI controller."""
        self.console.print("\n[bold cyan]🤖 AI Dropshipping Controller Initializing...[/bold cyan]\n")
        
        # Check if credentials exist
        cm = CredentialManager()
        try:
            cm.load_credentials()
        except FileNotFoundError:
            self.console.print("[bold red]❌ No credentials found. Running setup...[/bold red]")
            cm.setup_credentials()
            
        # Initialize orchestrator
        self.orchestrator = DropshippingOrchestrator()
        await self.orchestrator.initialize()
        
        self.console.print("[bold green]✅ AI Controller Ready![/bold green]")
        self.console.print("[dim]I'll manage your dropshipping business autonomously.[/dim]\n")
        
    async def run(self):
        """Run the AI controller interface."""
        await self.initialize()
        
        self.console.print(Panel.fit(
            "[bold]AI Dropshipping Assistant[/bold]\n"
            "I'll handle everything autonomously while keeping you informed.\n"
            "Type 'help' for commands or just tell me what you want.",
            title="🤖 Welcome",
            border_style="cyan"
        ))
        
        # Start autonomous operation
        await self._start_system()
        
        # Interactive loop
        while True:
            try:
                # Get user input
                user_input = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: prompt(
                        "\n💬 You: ",
                        history=self.command_history,
                        auto_suggest=AutoSuggestFromHistory()
                    )
                )
                
                if not user_input.strip():
                    continue
                    
                # Process input
                await self._process_input(user_input.strip())
                
            except KeyboardInterrupt:
                self.console.print("\n[yellow]Interrupted. Type 'exit' to quit.[/yellow]")
            except EOFError:
                break
                
        await self._cleanup()
        
    async def _process_input(self, user_input: str):
        """Process user input - either commands or natural language."""
        # Check if it's a command
        parts = user_input.split()
        command = parts[0].lower()
        
        if command in self.commands:
            # Execute command
            await self.commands[command](*parts[1:])
        else:
            # Natural language processing
            await self._handle_natural_language(user_input)
            
    async def _handle_natural_language(self, input_text: str):
        """Handle natural language requests."""
        self.console.print(f"\n[cyan]🤖 AI: Processing your request...[/cyan]")
        
        # Analyze intent
        input_lower = input_text.lower()
        
        if any(word in input_lower for word in ['profit', 'money', 'earning', 'revenue']):
            await self._check_profits()
        elif any(word in input_lower for word in ['product', 'opportunity', 'find', 'search']):
            await self._trigger_scan()
        elif any(word in input_lower for word in ['budget', 'spend', 'cost']):
            await self._check_budget()
        elif any(word in input_lower for word in ['order', 'customer', 'shipping']):
            await self._check_orders()
        elif any(word in input_lower for word in ['stop', 'pause', 'halt']):
            await self._stop_system()
        elif any(word in input_lower for word in ['start', 'resume', 'begin']):
            await self._start_system()
        else:
            # General status
            await self._show_status()
            
    async def _start_system(self):
        """Start autonomous operation."""
        if self.running:
            self.console.print("[yellow]System already running.[/yellow]")
            return
            
        self.console.print("\n[bold green]🚀 Starting Autonomous Operation[/bold green]")
        
        # Start orchestrator
        asyncio.create_task(self.orchestrator.start())
        self.running = True
        
        # Show initial status
        await asyncio.sleep(2)
        await self._show_status()
        
        self.console.print("\n[green]✅ System is now running autonomously![/green]")
        self.console.print("[dim]I'll find products, make purchases, create listings, and fulfill orders automatically.[/dim]")
        
    async def _stop_system(self):
        """Stop autonomous operation."""
        if not self.running:
            self.console.print("[yellow]System already stopped.[/yellow]")
            return
            
        self.console.print("\n[bold red]🛑 Stopping System...[/bold red]")
        await self.orchestrator.stop()
        self.running = False
        self.console.print("[green]System stopped.[/green]")
        
    async def _show_status(self):
        """Show comprehensive system status."""
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            transient=True,
        ) as progress:
            task = progress.add_task("[cyan]Gathering system status...", total=None)
            
            # Get dashboard data
            data = self.orchestrator.get_dashboard_data()
            
            progress.stop()
            
        # Create status tables
        self._display_system_overview(data)
        self._display_agent_status(data['agents'])
        self._display_financial_status(data.get('budget', {}))
        self._display_recent_activity(data.get('recent_opportunities', []))
        
    def _display_system_overview(self, data: Dict[str, Any]):
        """Display system overview."""
        status_color = "green" if data['system_health'] == 'operational' else "red"
        
        self.console.print(Panel(
            f"[bold {status_color}]Status: {data['system_health'].upper()}[/bold {status_color}]\n"
            f"Last Update: {datetime.fromisoformat(data['last_update']).strftime('%Y-%m-%d %H:%M:%S')}",
            title="🎯 System Overview",
            border_style="blue"
        ))
        
    def _display_agent_status(self, agents: Dict[str, Any]):
        """Display agent status table."""
        table = Table(title="🤖 Agent Status", show_header=True, header_style="bold cyan")
        table.add_column("Agent", style="cyan", width=20)
        table.add_column("Status", justify="center", width=10)
        table.add_column("Queue", justify="center", width=10)
        
        for agent_id, status in agents.items():
            status_icon = "🟢" if status['active'] else "🔴"
            table.add_row(
                agent_id.replace('_', ' ').title(),
                status_icon,
                str(status['queue_size'])
            )
            
        self.console.print(table)
        
    def _display_financial_status(self, budget: Dict[str, Any]):
        """Display financial status."""
        if not budget:
            return
            
        table = Table(title="💰 Financial Status", show_header=True, header_style="bold green")
        table.add_column("Metric", style="green", width=20)
        table.add_column("Value", justify="right", width=15)
        
        table.add_row("Available Budget", f"€{budget.get('available', 0):.2f}")
        table.add_row("Spent Today", f"€{budget.get('spent_today', 0):.2f}")
        table.add_row("Reserved", f"€{budget.get('reserved', 0):.2f}")
        
        self.console.print(table)
        
    def _display_recent_activity(self, opportunities: List[Dict[str, Any]]):
        """Display recent opportunities."""
        if not opportunities:
            self.console.print("\n[dim]No recent opportunities found.[/dim]")
            return
            
        table = Table(title="📊 Recent Opportunities", show_header=True, header_style="bold yellow")
        table.add_column("Product", style="yellow", width=30)
        table.add_column("Investment", justify="right", width=10)
        table.add_column("Profit", justify="right", width=10)
        table.add_column("ROI", justify="right", width=10)
        
        for opp in opportunities[:5]:
            table.add_row(
                opp['title'][:30] + "..." if len(opp.get('title', '')) > 30 else opp.get('title', 'Unknown'),
                f"€{opp.get('investment', 0):.2f}",
                f"€{opp.get('profit', 0):.2f}",
                f"{opp.get('roi', 0):.0f}%"
            )
            
        self.console.print(table)
        
    async def _trigger_scan(self):
        """Trigger opportunity scan."""
        self.console.print("\n[cyan]🔍 Initiating market scan...[/cyan]")
        
        result = await self.orchestrator.execute_command('scan_now', {
            'categories': ['electronics', 'fashion', 'home', 'toys']
        })
        
        if result.get('status') == 'completed':
            found = result.get('opportunities_found', 0)
            self.console.print(f"[green]✅ Scan complete! Found {found} opportunities.[/green]")
            
            # Show top opportunities
            top_opps = result.get('top_opportunities', [])
            if top_opps:
                self._display_recent_activity(top_opps)
                
                # Make autonomous decision
                await self._evaluate_opportunities(top_opps)
        else:
            self.console.print(f"[red]❌ Scan failed: {result.get('error', 'Unknown error')}[/red]")
            
    async def _evaluate_opportunities(self, opportunities: List[Dict[str, Any]]):
        """AI evaluates opportunities and makes decisions."""
        self.console.print("\n[cyan]🤔 Evaluating opportunities...[/cyan]")
        
        for opp in opportunities[:3]:  # Top 3
            roi = opp.get('roi', 0)
            investment = opp.get('investment', 0)
            
            # Decision logic
            if roi > 50 and investment <= 10:
                decision = "BUY"
                reason = f"Excellent ROI ({roi}%) with low investment (€{investment:.2f})"
            elif roi > 35 and investment <= 8:
                decision = "CONSIDER"
                reason = f"Good ROI ({roi}%) with reasonable investment"
            else:
                decision = "SKIP"
                reason = f"ROI or investment doesn't meet criteria"
                
            self.console.print(f"\n[bold]Product:[/bold] {opp.get('title', 'Unknown')[:50]}...")
            self.console.print(f"[bold]Decision:[/bold] [{'green' if decision == 'BUY' else 'yellow' if decision == 'CONSIDER' else 'red'}]{decision}[/]")
            self.console.print(f"[dim]Reason: {reason}[/dim]")
            
            # Log decision
            self.decision_log.append({
                'timestamp': datetime.utcnow(),
                'product': opp.get('title'),
                'decision': decision,
                'reason': reason,
                'roi': roi,
                'investment': investment
            })
            
            # Execute decision
            if decision == "BUY" and self.running:
                self.console.print("[green]→ Initiating automatic purchase...[/green]")
                # The system will handle it autonomously
                
    async def _check_budget(self):
        """Check budget status."""
        result = await self.orchestrator.execute_command('budget_status')
        
        if 'error' not in result:
            self.console.print(Panel(
                f"[bold]Budget Overview[/bold]\n\n"
                f"Total Budget: €{result.get('total_budget', 0):.2f}\n"
                f"Available: €{result.get('available_budget', 0):.2f}\n"
                f"Spent Today: €{result.get('spent_today', 0):.2f}\n"
                f"This Week: €{result.get('spent_this_week', 0):.2f}\n"
                f"This Month: €{result.get('spent_this_month', 0):.2f}\n"
                f"Reserved: €{result.get('reserved_funds', 0):.2f}",
                title="💰 Budget Status",
                border_style="green"
            ))
        else:
            self.console.print(f"[red]Error: {result['error']}[/red]")
            
    async def _check_orders(self):
        """Check order status."""
        result = await self.orchestrator.execute_command('order_status', {'status': 'all'})
        
        if 'error' not in result:
            orders = result.get('orders', [])
            if orders:
                table = Table(title="📦 Recent Orders", show_header=True, header_style="bold blue")
                table.add_column("Order ID", style="blue", width=20)
                table.add_column("Customer", width=20)
                table.add_column("Status", width=15)
                table.add_column("Profit", justify="right", width=10)
                
                for order in orders[:10]:
                    status_color = "green" if order['status'] == 'delivered' else "yellow"
                    table.add_row(
                        order['ebay_order_id'][:20] + "...",
                        order['customer'][:20],
                        f"[{status_color}]{order['status']}[/{status_color}]",
                        f"€{order.get('profit', 0):.2f}" if order.get('profit') else "-"
                    )
                    
                self.console.print(table)
                self.console.print(f"\n[dim]Total orders: {result.get('total_count', 0)}[/dim]")
            else:
                self.console.print("[dim]No orders yet.[/dim]")
        else:
            self.console.print(f"[red]Error: {result['error']}[/red]")
            
    async def _check_profits(self):
        """Check profit summary."""
        # Get orders with profit data
        result = await self.orchestrator.execute_command('order_status', {'status': 'all'})
        
        if 'error' not in result:
            orders = result.get('orders', [])
            total_profit = sum(o.get('profit', 0) for o in orders if o.get('profit'))
            delivered = len([o for o in orders if o['status'] == 'delivered'])
            pending = len([o for o in orders if o['status'] in ['pending', 'ordered', 'shipped']])
            
            self.console.print(Panel(
                f"[bold]Profit Summary[/bold]\n\n"
                f"Total Profit: [bold green]€{total_profit:.2f}[/bold green]\n"
                f"Delivered Orders: {delivered}\n"
                f"Pending Orders: {pending}\n"
                f"Average Profit: €{(total_profit / len(orders)):.2f}" if orders else "€0.00",
                title="💸 Profit Report",
                border_style="green"
            ))
            
    async def _optimize_strategy(self):
        """Optimize dropshipping strategy based on data."""
        self.console.print("\n[cyan]🧠 Analyzing performance and optimizing strategy...[/cyan]")
        
        # Get knowledge summary
        summary = await self.orchestrator.kees.get_summary()
        
        # Analyze patterns
        insights = []
        
        # Check pattern performance
        patterns = summary.get('patterns', {})
        for pattern_type, stats in patterns.items():
            if stats['count'] > 0 and stats['avg_confidence'] > 0.7:
                insights.append(f"Strong {pattern_type} pattern detected (confidence: {stats['avg_confidence']:.0%})")
                
        # Vector storage insights
        if 'vector_storage' in summary:
            storage = summary['vector_storage']
            insights.append(f"Analyzed {storage['index_vectors']} historical data points")
            
        # Display optimization suggestions
        self.console.print(Panel(
            "[bold]Strategy Optimization[/bold]\n\n" +
            "\n".join(f"• {insight}" for insight in insights) if insights else "Gathering more data...",
            title="🎯 AI Recommendations",
            border_style="cyan"
        ))
        
        # Make strategic decisions
        if patterns.get('high_demand', {}).get('count', 0) > 5:
            self.console.print("\n[green]→ Focusing on high-demand products[/green]")
        if patterns.get('low_competition', {}).get('count', 0) > 3:
            self.console.print("[green]→ Prioritizing low-competition niches[/green]")
            
    async def _generate_report(self):
        """Generate comprehensive business report."""
        self.console.print("\n[cyan]📊 Generating Business Report...[/cyan]")
        
        # Gather all data
        data = self.orchestrator.get_dashboard_data()
        budget = await self.orchestrator.execute_command('budget_status')
        orders = await self.orchestrator.execute_command('order_status', {'status': 'all'})
        knowledge = await self.orchestrator.kees.get_summary()
        
        # Create report
        report = f"""
[bold]DROPSHIPPING BUSINESS REPORT[/bold]
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

[bold]Executive Summary[/bold]
System Status: {data['system_health']}
Total Investment: €{budget.get('spent_this_month', 0):.2f}
Total Profit: €{sum(o.get('profit', 0) for o in orders.get('orders', []) if o.get('profit')):.2f}
Active Listings: {len([a for a in data['agents'].values() if a['active']])}

[bold]Financial Performance[/bold]
Available Budget: €{budget.get('available_budget', 0):.2f}
ROI This Month: {(sum(o.get('profit', 0) for o in orders.get('orders', []) if o.get('profit')) / max(budget.get('spent_this_month', 1), 1) * 100):.1f}%

[bold]Operational Metrics[/bold]
Total Orders: {orders.get('total_count', 0)}
Opportunities Analyzed: {knowledge.get('total_insights', 0)}
Success Patterns: {len([p for p in knowledge.get('patterns', {}).values() if p.get('count', 0) > 0])}

[bold]AI Decisions Made[/bold]
Total Decisions: {len(self.decision_log)}
Buy Decisions: {len([d for d in self.decision_log if d['decision'] == 'BUY'])}
Average ROI of Purchases: {sum(d['roi'] for d in self.decision_log if d['decision'] == 'BUY') / max(len([d for d in self.decision_log if d['decision'] == 'BUY']), 1):.1f}%
"""
        
        self.console.print(Panel(report, title="📈 Business Report", border_style="blue"))
        
        # Save report
        report_file = f"reports/report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        # Would save to file in production
        
    async def _show_help(self):
        """Show help information."""
        help_text = """
[bold]Available Commands:[/bold]

  [cyan]start[/cyan]      - Start autonomous operation
  [cyan]stop[/cyan]       - Stop all operations
  [cyan]status[/cyan]     - Show system status
  [cyan]scan[/cyan]       - Scan for opportunities
  [cyan]budget[/cyan]     - Check budget status
  [cyan]orders[/cyan]     - Check order status
  [cyan]optimize[/cyan]   - Optimize strategy
  [cyan]report[/cyan]     - Generate business report
  [cyan]help[/cyan]       - Show this help
  [cyan]exit[/cyan]       - Exit the system

[bold]Natural Language:[/bold]
Just tell me what you want in plain English!

Examples:
  • "Show me the profits"
  • "Find new products"
  • "How's the budget?"
  • "Any new orders?"
"""
        self.console.print(Panel(help_text, title="🤖 AI Assistant Help", border_style="cyan"))
        
    async def _exit_system(self):
        """Exit the system gracefully."""
        if self.running:
            self.console.print("\n[yellow]Stopping system before exit...[/yellow]")
            await self._stop_system()
            
        self.console.print("\n[bold green]Thanks for using AI Dropshipping Controller![/bold green]")
        self.console.print("[dim]Your business will continue to run if configured as a service.[/dim]\n")
        sys.exit(0)
        
    async def _cleanup(self):
        """Cleanup resources."""
        if self.running:
            await self.orchestrator.stop()
            
    async def _make_decision(self, *args):
        """Make a specific decision based on context."""
        if not args:
            self.console.print("[yellow]What decision should I make?[/yellow]")
            return
            
        decision_type = args[0].lower()
        
        if decision_type == "purchase":
            # Get top opportunity
            data = self.orchestrator.get_dashboard_data()
            if data.get('recent_opportunities'):
                opp = data['recent_opportunities'][0]
                self.console.print(f"\n[cyan]Evaluating purchase decision for: {opp['title'][:50]}...[/cyan]")
                self.console.print(f"Investment: €{opp['investment']:.2f}, Expected ROI: {opp['roi']:.0f}%")
                
                if opp['roi'] > 40 and opp['investment'] <= 10:
                    self.console.print("[bold green]✅ DECISION: Purchase approved![/bold green]")
                    self.console.print("[dim]High ROI with acceptable investment. Proceeding with purchase.[/dim]")
                else:
                    self.console.print("[bold red]❌ DECISION: Purchase declined.[/bold red]")
                    self.console.print("[dim]ROI or investment doesn't meet our criteria.[/dim]")
            else:
                self.console.print("[yellow]No opportunities available for decision.[/yellow]")
                
    async def _analyze_opportunity(self, *args):
        """Analyze a specific opportunity in detail."""
        self.console.print("\n[cyan]🔬 Performing deep opportunity analysis...[/cyan]")
        
        # Get recent opportunities
        data = self.orchestrator.get_dashboard_data()
        opportunities = data.get('recent_opportunities', [])
        
        if not opportunities:
            self.console.print("[yellow]No opportunities to analyze. Run a scan first.[/yellow]")
            return
            
        # Analyze top opportunity
        opp = opportunities[0]
        
        # Find similar historical cases
        similar = await self.orchestrator.kees.find_similar_conditions({
            'price': opp.get('investment', 0),
            'category': opp.get('category', 'general'),
            'competition_level': opp.get('competition', 'medium'),
            'profit_margin': opp.get('roi', 0)
        })
        
        # Display analysis
        self.console.print(Panel(
            f"[bold]Opportunity Analysis[/bold]\n\n"
            f"Product: {opp['title'][:60]}...\n"
            f"Category: {opp.get('category', 'Unknown')}\n"
            f"Investment: €{opp['investment']:.2f}\n"
            f"Expected Profit: €{opp['profit']:.2f}\n"
            f"ROI: {opp['roi']:.0f}%\n"
            f"Competition: {opp.get('competition', 'Unknown')}\n"
            f"Risk Level: {opp.get('risk_level', 'Unknown')}",
            title="📊 Opportunity Details",
            border_style="yellow"
        ))
        
        if similar:
            self.console.print("\n[bold]Historical Similar Cases:[/bold]")
            for i, case in enumerate(similar[:3], 1):
                self.console.print(f"\n{i}. Similarity: {case['similarity_score']:.0%}")
                for insight in case['insights']:
                    self.console.print(f"   • {insight}")
                    
        # AI recommendation
        if opp['roi'] > 40 and opp.get('risk_level') != 'high':
            self.console.print("\n[bold green]🤖 AI Recommendation: STRONG BUY[/bold green]")
            self.console.print("[dim]This opportunity shows excellent potential with manageable risk.[/dim]")
        elif opp['roi'] > 30:
            self.console.print("\n[bold yellow]🤖 AI Recommendation: CONSIDER[/bold yellow]")
            self.console.print("[dim]Good opportunity but evaluate competition carefully.[/dim]")
        else:
            self.console.print("\n[bold red]🤖 AI Recommendation: PASS[/bold red]")
            self.console.print("[dim]Better opportunities likely available.[/dim]")


def main():
    """Main entry point for AI controller."""
    controller = AIController()
    asyncio.run(controller.run())


if __name__ == "__main__":
    main()