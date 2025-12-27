"""
Sistema de alertas para trading system
Soporta Telegram y Discord para notificaciones en tiempo real
"""

import asyncio
import requests
from dataclasses import dataclass
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime


class AlertSeverity(Enum):
    """Severidad de alertas"""
    INFO = "info"           # Informativo
    WARNING = "warning"     # Advertencia
    ERROR = "error"         # Error
    CRITICAL = "critical"   # Crítico (requiere atención inmediata)


class AlertChannel(Enum):
    """Canales de alerta"""
    TELEGRAM = "telegram"
    DISCORD = "discord"
    ALL = "all"


@dataclass
class Alert:
    """Representación de una alerta"""
    severity: AlertSeverity
    title: str
    message: str
    timestamp: datetime = None
    symbol: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()
    
    def format_message(self) -> str:
        """Formatear alerta para display"""
        emoji_map = {
            AlertSeverity.INFO: "ℹ️",
            AlertSeverity.WARNING: "⚠️",
            AlertSeverity.ERROR: "❌",
            AlertSeverity.CRITICAL: "🚨"
        }
        
        emoji = emoji_map.get(self.severity, "📢")
        timestamp_str = self.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC")
        
        lines = [
            f"{emoji} **{self.title}**",
            f"Severity: {self.severity.value.upper()}",
            f"Time: {timestamp_str}"
        ]
        
        if self.symbol:
            lines.append(f"Symbol: {self.symbol}")
        
        lines.append("")
        lines.append(self.message)
        
        if self.data:
            lines.append("")
            lines.append("**Details:**")
            for key, value in self.data.items():
                lines.append(f"  • {key}: {value}")
        
        return "\n".join(lines)


class TelegramAlerter:
    """
    Alerter para Telegram
    
    Usage:
        alerter = TelegramAlerter(
            bot_token="YOUR_BOT_TOKEN",
            chat_id="YOUR_CHAT_ID"
        )
        
        alerter.send_alert(
            severity=AlertSeverity.WARNING,
            title="High Volatility",
            message="BTC volatility spike detected",
            symbol="BTCUSD_PERP"
        )
    
    Setup:
    1. Crear bot con @BotFather en Telegram
    2. Obtener bot_token
    3. Obtener chat_id (usar @userinfobot)
    """
    
    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        parse_mode: str = "Markdown",
        disable_notification: bool = False
    ):
        """
        Initialize Telegram alerter
        
        Args:
            bot_token: Token del bot de Telegram
            chat_id: ID del chat donde enviar mensajes
            parse_mode: Markdown o HTML
            disable_notification: Si desactivar notificaciones de sonido
        """
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.parse_mode = parse_mode
        self.disable_notification = disable_notification
        
        self.api_url = f"https://api.telegram.org/bot{bot_token}"
        
        # Stats
        self.sent_count = 0
        self.error_count = 0
    
    def send_alert(
        self,
        severity: AlertSeverity,
        title: str,
        message: str,
        symbol: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Enviar alerta por Telegram
        
        Returns:
            True si se envió correctamente
        """
        alert = Alert(
            severity=severity,
            title=title,
            message=message,
            symbol=symbol,
            data=data
        )
        
        return self.send_alert_object(alert)
    
    def send_alert_object(self, alert: Alert) -> bool:
        """Enviar alerta pre-formateada"""
        try:
            text = alert.format_message()
            
            # Para Telegram Markdown, ajustar formato
            text = text.replace("**", "*")  # Markdown usa * para bold
            
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": self.parse_mode,
                "disable_notification": self.disable_notification
            }
            
            response = requests.post(
                f"{self.api_url}/sendMessage",
                json=payload,
                timeout=10
            )
            
            if response.status_code == 200:
                self.sent_count += 1
                return True
            else:
                self.error_count += 1
                print(f"Telegram API error: {response.status_code} - {response.text}")
                return False
        
        except Exception as e:
            self.error_count += 1
            print(f"Error sending Telegram alert: {e}")
            return False
    
    def test_connection(self) -> bool:
        """Test conectividad con Telegram"""
        try:
            response = requests.get(
                f"{self.api_url}/getMe",
                timeout=5
            )
            return response.status_code == 200
        except:
            return False


class DiscordAlerter:
    """
    Alerter para Discord
    
    Usage:
        alerter = DiscordAlerter(
            webhook_url="YOUR_WEBHOOK_URL"
        )
        
        alerter.send_alert(
            severity=AlertSeverity.ERROR,
            title="Order Failed",
            message="Failed to place order",
            symbol="BTCUSD_PERP"
        )
    
    Setup:
    1. Server Settings → Integrations → Webhooks
    2. Create Webhook
    3. Copy Webhook URL
    """
    
    def __init__(
        self,
        webhook_url: str,
        username: str = "Trading Bot",
        avatar_url: Optional[str] = None
    ):
        """
        Initialize Discord alerter
        
        Args:
            webhook_url: URL del webhook de Discord
            username: Nombre del bot
            avatar_url: URL del avatar (opcional)
        """
        self.webhook_url = webhook_url
        self.username = username
        self.avatar_url = avatar_url
        
        # Stats
        self.sent_count = 0
        self.error_count = 0
    
    def send_alert(
        self,
        severity: AlertSeverity,
        title: str,
        message: str,
        symbol: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Enviar alerta por Discord
        
        Returns:
            True si se envió correctamente
        """
        alert = Alert(
            severity=severity,
            title=title,
            message=message,
            symbol=symbol,
            data=data
        )
        
        return self.send_alert_object(alert)
    
    def send_alert_object(self, alert: Alert) -> bool:
        """Enviar alerta pre-formateada usando Discord embeds"""
        try:
            # Color por severidad
            color_map = {
                AlertSeverity.INFO: 0x3498db,      # Blue
                AlertSeverity.WARNING: 0xf39c12,   # Orange
                AlertSeverity.ERROR: 0xe74c3c,     # Red
                AlertSeverity.CRITICAL: 0x8b0000   # Dark Red
            }
            
            color = color_map.get(alert.severity, 0x95a5a6)
            
            # Construir embed
            embed = {
                "title": alert.title,
                "description": alert.message,
                "color": color,
                "timestamp": alert.timestamp.isoformat(),
                "fields": []
            }
            
            # Agregar severity
            embed["fields"].append({
                "name": "Severity",
                "value": alert.severity.value.upper(),
                "inline": True
            })
            
            # Agregar symbol si existe
            if alert.symbol:
                embed["fields"].append({
                    "name": "Symbol",
                    "value": alert.symbol,
                    "inline": True
                })
            
            # Agregar data si existe
            if alert.data:
                for key, value in alert.data.items():
                    embed["fields"].append({
                        "name": key,
                        "value": str(value),
                        "inline": True
                    })
            
            # Construir payload
            payload = {
                "username": self.username,
                "embeds": [embed]
            }
            
            if self.avatar_url:
                payload["avatar_url"] = self.avatar_url
            
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=10
            )
            
            if response.status_code in [200, 204]:
                self.sent_count += 1
                return True
            else:
                self.error_count += 1
                print(f"Discord webhook error: {response.status_code} - {response.text}")
                return False
        
        except Exception as e:
            self.error_count += 1
            print(f"Error sending Discord alert: {e}")
            return False
    
    def test_connection(self) -> bool:
        """Test conectividad con Discord"""
        try:
            payload = {
                "username": self.username,
                "content": "🔍 Connection test"
            }
            
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=5
            )
            
            return response.status_code in [200, 204]
        except:
            return False


class AlertManager:
    """
    Manager central de alertas
    
    Maneja múltiples canales y filtrado por severidad
    
    Usage:
        manager = AlertManager()
        
        # Setup canales
        manager.setup_telegram(bot_token="...", chat_id="...")
        manager.setup_discord(webhook_url="...")
        
        # Enviar alertas
        manager.alert(
            severity=AlertSeverity.WARNING,
            title="High Risk",
            message="Position size exceeds limit",
            symbol="BTCUSD_PERP",
            channels=[AlertChannel.TELEGRAM]
        )
    """
    
    def __init__(
        self,
        min_severity: AlertSeverity = AlertSeverity.INFO
    ):
        """
        Initialize alert manager
        
        Args:
            min_severity: Severidad mínima para enviar alertas
        """
        self.min_severity = min_severity
        
        # Alerters
        self.telegram: Optional[TelegramAlerter] = None
        self.discord: Optional[DiscordAlerter] = None
        
        # History (últimas 100 alertas)
        self.alert_history: List[Alert] = []
        self.max_history = 100
    
    def setup_telegram(
        self,
        bot_token: str,
        chat_id: str,
        **kwargs
    ):
        """Setup Telegram alerter"""
        self.telegram = TelegramAlerter(
            bot_token=bot_token,
            chat_id=chat_id,
            **kwargs
        )
    
    def setup_discord(
        self,
        webhook_url: str,
        **kwargs
    ):
        """Setup Discord alerter"""
        self.discord = DiscordAlerter(
            webhook_url=webhook_url,
            **kwargs
        )
    
    def alert(
        self,
        severity: AlertSeverity,
        title: str,
        message: str,
        symbol: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
        channels: List[AlertChannel] = None
    ):
        """
        Enviar alerta a canales especificados
        
        Args:
            severity: Severidad de la alerta
            title: Título
            message: Mensaje
            symbol: Símbolo (opcional)
            data: Data adicional (opcional)
            channels: Lista de canales (default: todos los configurados)
        """
        # Filtrar por severidad
        severity_order = {
            AlertSeverity.INFO: 0,
            AlertSeverity.WARNING: 1,
            AlertSeverity.ERROR: 2,
            AlertSeverity.CRITICAL: 3
        }
        
        if severity_order[severity] < severity_order[self.min_severity]:
            return
        
        # Crear alerta
        alert = Alert(
            severity=severity,
            title=title,
            message=message,
            symbol=symbol,
            data=data
        )
        
        # Agregar a history
        self.alert_history.append(alert)
        if len(self.alert_history) > self.max_history:
            self.alert_history.pop(0)
        
        # Determinar canales
        if channels is None:
            channels = []
            if self.telegram:
                channels.append(AlertChannel.TELEGRAM)
            if self.discord:
                channels.append(AlertChannel.DISCORD)
        
        if AlertChannel.ALL in channels:
            channels = [AlertChannel.TELEGRAM, AlertChannel.DISCORD]
        
        # Enviar a cada canal
        for channel in channels:
            if channel == AlertChannel.TELEGRAM and self.telegram:
                self.telegram.send_alert_object(alert)
            elif channel == AlertChannel.DISCORD and self.discord:
                self.discord.send_alert_object(alert)
    
    def get_stats(self) -> Dict:
        """Obtener estadísticas de alertas"""
        stats = {
            "total_alerts": len(self.alert_history),
            "by_severity": {
                "info": 0,
                "warning": 0,
                "error": 0,
                "critical": 0
            }
        }
        
        for alert in self.alert_history:
            stats["by_severity"][alert.severity.value] += 1
        
        if self.telegram:
            stats["telegram"] = {
                "sent": self.telegram.sent_count,
                "errors": self.telegram.error_count
            }
        
        if self.discord:
            stats["discord"] = {
                "sent": self.discord.sent_count,
                "errors": self.discord.error_count
            }
        
        return stats


# ============================================================================
# GLOBAL ALERT MANAGER
# ============================================================================

_global_alert_manager: Optional[AlertManager] = None


def get_alert_manager(**kwargs) -> AlertManager:
    """Get or create global alert manager"""
    global _global_alert_manager
    
    if _global_alert_manager is None:
        _global_alert_manager = AlertManager(**kwargs)
    
    return _global_alert_manager


def reset_alert_manager():
    """Reset global alert manager"""
    global _global_alert_manager
    _global_alert_manager = None


# ============================================================================
# EJEMPLO DE USO
# ============================================================================

if __name__ == "__main__":
    import os
    
    # Setup
    manager = get_alert_manager(min_severity=AlertSeverity.INFO)
    
    # Configurar Telegram (usar variables de entorno)
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
    telegram_chat = os.getenv("TELEGRAM_CHAT_ID")
    
    if telegram_token and telegram_chat:
        manager.setup_telegram(
            bot_token=telegram_token,
            chat_id=telegram_chat
        )
        print("✅ Telegram configured")
    else:
        print("⚠️  Telegram not configured (set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)")
    
    # Configurar Discord (usar variables de entorno)
    discord_webhook = os.getenv("DISCORD_WEBHOOK_URL")
    
    if discord_webhook:
        manager.setup_discord(
            webhook_url=discord_webhook,
            username="Trading Bot Demo"
        )
        print("✅ Discord configured")
    else:
        print("⚠️  Discord not configured (set DISCORD_WEBHOOK_URL)")
    
    print()
    print("=" * 80)
    print("📢 TESTING ALERTS")
    print("=" * 80)
    
    # Test alerts
    manager.alert(
        severity=AlertSeverity.INFO,
        title="System Started",
        message="Trading system initialized successfully",
        data={"version": "1.0.0", "environment": "testnet"}
    )
    
    manager.alert(
        severity=AlertSeverity.WARNING,
        title="High Volatility",
        message="BTC experiencing high volatility",
        symbol="BTCUSD_PERP",
        data={"volatility": "15%", "avg_volatility": "8%"}
    )
    
    manager.alert(
        severity=AlertSeverity.ERROR,
        title="Order Failed",
        message="Failed to place order due to insufficient margin",
        symbol="ETHUSD_PERP",
        data={"required_margin": 1000, "available_margin": 500}
    )
    
    manager.alert(
        severity=AlertSeverity.CRITICAL,
        title="Emergency Stop",
        message="System paused due to excessive losses",
        data={"daily_loss": "-5%", "threshold": "-3%"}
    )
    
    # Stats
    print()
    print("=" * 80)
    print("📊 STATS")
    print("=" * 80)
    import json
    print(json.dumps(manager.get_stats(), indent=2))
    
    print()
    print("✅ Alertas enviadas (check Telegram/Discord)")
