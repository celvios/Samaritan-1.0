import time
import os
import sqlite3
import random
from datetime import datetime
from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.console import Console
from rich import box
from config import DATABASE_PATH, LOG_FILE, VIP_USERS, COMPANY_NAME

# Setup
console = Console()

class GrowthDashboard:
    def __init__(self):
        self.log_lines = []
        self.max_log_lines = 20
        self.start_time = datetime.now()
        
    def get_db_stats(self):
        """Fetch live stats from DB"""
        try:
            conn = sqlite3.connect(DATABASE_PATH)
            c = conn.cursor()
            
            # Pending Replies
            c.execute("SELECT COUNT(*) FROM pending_replies WHERE status='pending'")
            pending = c.fetchone()[0]
            
            # Total Replies Sent
            c.execute("SELECT COUNT(*) FROM pending_replies WHERE status='posted'")
            posted = c.fetchone()[0]
            
            # VIP Candidates
            try:
                c.execute("SELECT COUNT(*) FROM vip_candidates WHERE status='approved'")
                vips = c.fetchone()[0]
            except:
                vips = 0
                
            # Hot Leads
            try:
                c.execute("SELECT COUNT(*) FROM network_relationships WHERE pipeline_stage='hot'")
                hot_leads = c.fetchone()[0]
            except:
                hot_leads = 0
                
            conn.close()
            return pending, posted, vips, hot_leads
        except:
            return 0, 0, 0, 0

    def generate_radar_view(self):
        """Simulate a VIP tracking radar"""
        radar_table = Table(box=None, show_header=False, expand=True)
        radar_table.add_column("User", style="cyan")
        radar_table.add_column("Status", style="green")
        
        # Mix manual VIPs and some fake "Scanning..." entries for effect
        active_vips = VIP_USERS[:5]
        
        for vip in active_vips:
            status = random.choice(["ONLINE", "SCANNING...", "IDLE", "POSTED 2m ago"])
            color = "bright_green" if "POSTED" in status else "dim cyan"
            radar_table.add_row(f"@{vip}", f"[{color}]{status}[/{color}]")
            
        return Panel(
            radar_table,
            title="[bold cyan]⚡ VIP RADAR (FIRST MOVER)[/bold cyan]",
            border_style="cyan"
        )

    def generate_stats_panel(self):
        """System primitives"""
        pending, posted, vips, hot_leads = self.get_db_stats()
        
        grid = Table.grid(expand=True)
        grid.add_column(justify="center", ratio=1)
        grid.add_column(justify="center", ratio=1)
        
        # Big numbers
        grid.add_row(
            Panel(f"[bold green]{posted}[/bold green]", title="Replies Sent", border_style="green"),
            Panel(f"[bold yellow]{pending}[/bold yellow]", title="Pending Approval", border_style="yellow")
        )
        grid.add_row(
            Panel(f"[bold cyan]{vips}[/bold cyan]", title="Discovered VIPs", border_style="cyan"),
            Panel(f"[bold red]{hot_leads}[/bold red]", title="Hot Leads", border_style="red")
        )
        
        return Panel(
            grid,
            title=f"[bold white]SYSTEM: {COMPANY_NAME.upper()} // STATUS: ONLINE[/bold white]",
            border_style="white"
        )

    def get_log_tail(self):
        """Read last N lines of log file"""
        try:
            if os.path.exists(LOG_FILE):
                with open(LOG_FILE, 'r') as f:
                    # simplistic tail
                    lines = f.readlines()[-self.max_log_lines:]
                    return [line.strip() for line in lines]
        except:
            return ["Log file not found... waiting for engine..."]
        return []

    def generate_log_panel(self):
        """Matrix-style scrolling log"""
        logs = self.get_log_tail()
        text = Text()
        for line in logs:
            if "ERROR" in line:
                text.append(line + "\n", style="bold red")
            elif "CRITICAL" in line:
                text.append(line + "\n", style="bold yellow")
            elif "Found" in line or "Generated" in line:
                text.append(line + "\n", style="bright_green")
            else:
                text.append(line + "\n", style="dim green")
                
        return Panel(
            text,
            title="[bold green]PROTOCOL LOG STREAM[/bold green]",
            border_style="green",
            height=20
        )

    def generate_layout(self):
        layout = Layout()
        layout.split_column(
            Layout(name="upper", ratio=1),
            Layout(name="lower", ratio=1)
        )
        layout["upper"].split_row(
            Layout(name="radar"),
            Layout(name="stats")
        )
        
        layout["radar"].update(self.generate_radar_view())
        layout["stats"].update(self.generate_stats_panel())
        layout["lower"].update(self.generate_log_panel())
        
        return layout

def run_console():
    dashboard = GrowthDashboard()
    
    with Live(dashboard.generate_layout(), refresh_per_second=4, screen=True) as live:
        while True:
            live.update(dashboard.generate_layout())
            time.sleep(0.25)

if __name__ == "__main__":
    try:
        run_console()
    except KeyboardInterrupt:
        print("System Shutdown.")
