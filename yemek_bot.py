import requests
import json
import os
from datetime import datetime
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

class OfisYemekBot:
    def __init__(self):
        self.slack_webhook = os.getenv('SLACK_WEBHOOK_URL')
        self.slack_channel = os.getenv('SLACK_CHANNEL', '#ogle-yemegi')
        self.test_date = os.getenv('TEST_DATE', '')
        
        # Bugünün tarihini al (veya test tarihi)
        if self.test_date:
            self.today = datetime.strptime(self.test_date, '%Y-%m-%d')
        else:
            self.today = datetime.now(ZoneInfo("Europe/Istanbul"))
            
        print(f"🍽️ Ofis Yemek Bot başlatıldı - {self.today.strftime('%d.%m.%Y %A')}")
        
    def load_json(self, json_files: List[str], ad: str) -> Dict:
        """Tarih anahtarlı menü JSON'unu yükle (ilk bulunan dosya)"""
        try:
            for json_file in json_files:
                if os.path.exists(json_file):
                    print(f"📂 {ad} dosyası bulundu: {json_file}")
                    with open(json_file, 'r', encoding='utf-8') as f:
                        return json.load(f)

            print(f"❌ {ad} JSON dosyası bulunamadı!")
            return {}

        except Exception as e:
            print(f"❌ {ad} yükleme hatası: {e}")
            return {}

    def load_menu_data(self) -> Dict:
        """Normal yemek menüsünü yükle"""
        return self.load_json(['data/yemek_menusu.json', 'yemek_menusu.json'], "Yemek menüsü")

    def load_salata_data(self) -> Dict:
        """Salata menüsünü yükle"""
        return self.load_json(['data/salata_menusu.json', 'salata_menusu.json'], "Salata menüsü")

    def find_for_today(self, data: Dict, ad: str) -> Optional[Dict]:
        """Verilen menü verisinde bugünün kaydını bul"""
        today_key = self.today.strftime('%Y-%m-%d')
        print(f"🔍 {ad}: {today_key} aranıyor ({len(data)} gün mevcut)")

        if today_key in data:
            print(f"✅ {ad}: {today_key} için kayıt bulundu!")
            return data[today_key]

        print(f"ℹ️ {ad}: {today_key} için kayıt yok")
        return None

    def get_today_menu(self) -> Optional[Dict]:
        """Bugünün normal menüsünü al"""
        return self.find_for_today(self.load_menu_data(), "Yemek menüsü")

    def get_today_salata(self) -> Optional[Dict]:
        """Bugünün salata menüsünü al"""
        return self.find_for_today(self.load_salata_data(), "Salata menüsü")

    @staticmethod
    def liste_section(baslik: str, items: Optional[List[str]]) -> Optional[Dict]:
        """'• madde' listesi içeren bir Slack section bloğu (boşsa None)"""
        items = [i for i in (items or []) if i]
        if not items:
            return None
        text = '\n'.join(f"• {i}" for i in items)
        return {"type": "section", "text": {"type": "mrkdwn", "text": f"{baslik}\n{text}"}}

    def build_blocks(self, menu: Optional[Dict], salata: Optional[Dict]) -> List[Dict]:
        """Normal menü ve salata menüsünden tek bir Slack mesajı oluştur"""
        tarih = (menu or salata)['tarih']
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"🍽️ {tarih} - Bugünün Menüsü",
                    "emoji": True
                }
            },
            {"type": "divider"}
        ]

        # 1) Normal menü
        if menu:
            normal = [
                self.liste_section("🥣 *Çorbalar:*", menu.get('corbalar')),
                self.liste_section("🍖 *Ana Yemekler:*", menu.get('ana_yemekler')),
                self.liste_section("🥬 *Yan Yemekler:*", menu.get('yan_yemekler')),
                self.liste_section("🥗 *Salatalar:*", menu.get('salatalar')),
                self.liste_section("🍰 *Tatlılar:*", menu.get('tatlilar')),
            ]
            if menu.get('kalori'):
                normal.append({"type": "section", "text": {"type": "mrkdwn", "text": f"⚡ *Kalori:* {menu['kalori']}"}})
            normal = [b for b in normal if b]
            if normal:
                blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "🍛 *NORMAL MENÜ*"}})
                blocks.extend(normal)

        # 2) Salata menüsü
        if salata:
            items = (salata.get('corbalar') or []) + (salata.get('salatalar') or []) + (salata.get('yanlar') or [])
            sec = self.liste_section("🥙 *SALATA MENÜSÜ*", items)
            if sec:
                if salata.get('kalori'):
                    sec['text']['text'] += f"\n⚡ *Kalori:* {salata['kalori']}"
                if len(blocks) > 2:
                    blocks.append({"type": "divider"})
                blocks.append(sec)

        # Footer
        blocks.extend([
            {"type": "divider"},
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": "🤖 Ofis Yemek Bot | Afiyet olsun! 😋"
                    }
                ]
            }
        ])
        return blocks

    def send_slack_notification(self, menu: Optional[Dict], salata: Optional[Dict] = None) -> bool:
        """Slack'e normal menü + salata menüsünü tek mesajda gönder"""
        if not self.slack_webhook:
            print("❌ Slack webhook URL bulunamadı!")
            return False

        # Özel durum kontrolü (resmi tatil) - Sadece pass, mesaj gönderme
        if menu and menu.get('ozel_durum'):
            print(f"ℹ️ Özel durum tespit edildi: {menu.get('ozel_durum')} - Mesaj gönderilmiyor")
            return True

        blocks = self.build_blocks(menu, salata)

        payload = {
            "channel": self.slack_channel,
            "username": "Somer",
            "icon_emoji": ":smirk_cat:",
            "blocks": blocks
        }
        
        try:
            response = requests.post(self.slack_webhook, json=payload, timeout=10)
            
            if response.status_code == 200:
                print(f"✅ Yemek menüsü Slack'e gönderildi!")
                return True
            else:
                print(f"❌ Slack hatası: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Slack gönderim hatası: {e}")
            return False
    

    

    
    def run(self):
        """Ana çalıştırma fonksiyonu"""
        try:
            print(f"🔍 {self.today.strftime('%d.%m.%Y %A')} için menü aranıyor...")
            
            menu = self.get_today_menu()
            salata = self.get_today_salata()

            if menu or salata:
                success = self.send_slack_notification(menu, salata)
                if success:
                    print("✅ Yemek bot'u başarıyla çalıştı!")
                    return 0
                else:
                    print("❌ Slack bildirimi gönderilemedi")
                    return 1
            else:
                # Menü yoksa sessizce geç (hafta sonu, tatil, vs.)
                print("ℹ️ Menü bulunamadı - mesaj gönderilmiyor")
                return 0

        except Exception as e:
            print(f"❌ Bot hatası: {e}")
            return 1

if __name__ == "__main__":
    bot = OfisYemekBot()
    exit_code = bot.run()
    exit(exit_code)
