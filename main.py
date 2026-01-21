from nicegui import ui, app
import pandas as pd
import yfinance as yf
import gspread
import json
import os

# ==========================================
# 🔐 1. SETUP GOOGLE SHEETS CONNECTION
# ==========================================
# เราจะอ่าน Key จาก Environment Variable (เพื่อความปลอดภัยบน Cloud)
# แต่ถ้ารันในเครื่อง ให้แก้บรรทัดนี้เป็นชื่อไฟล์ json ของคุณตรงๆ ได้เลย
def get_google_sheet_data():
    try:
        # บน Render เราจะเอาเนื้อหาในไฟล์ JSON มาใส่ใน Environment Variable ชื่อ 'G_CREDENTIALS'
        json_creds = os.environ.get('G_CREDENTIALS') 
        
        if json_creds:
            creds_dict = json.loads(json_creds)
        else:
            # กรณีรันในเครื่อง (ใช้ไฟล์ .json ที่วางคู่กัน)
            creds_dict = json.load(open("service_account.json")) 

        gc = gspread.service_account_from_dict(creds_dict)
        
        # ใส่ชื่อไฟล์ Google Sheets ของคุณที่นี่
        sh = gc.open("MyStockPortfolio") 
        worksheet = sh.get_worksheet(0) # หน้าแรก
        
        # ดึงข้อมูลทั้งหมดมาเป็น DataFrame
        df = pd.DataFrame(worksheet.get_all_records())
        return df
    except Exception as e:
        print(f"Error reading sheet: {e}")
        return pd.DataFrame()

# ==========================================
# 💹 2. LOGIC: Fetch Prices & Calc
# ==========================================
async def update_dashboard():
    # 1. ดึงพอร์ตล่าสุดจาก Google Sheets
    df = get_google_sheet_data()
    
    if df.empty:
        ui.notify('ไม่สามารถอ่านข้อมูลจาก Google Sheets ได้', type='negative')
        return

    # 2. ดึงราคา Real-time จาก Yahoo Finance
    symbols = df['symbol'].astype(str).tolist()
    if not symbols: return

    try:
        tickers = yf.Tickers(" ".join(symbols))
        
        current_prices = []
        prices_change = []
        
        for sym in symbols:
            info = tickers.tickers[sym].info
            # ราคาปัจจุบัน (ถ้าตลาดปิด จะใช้ราคาปิดล่าสุด)
            price = info.get('currentPrice', info.get('previousClose', 0))
            prev_close = info.get('previousClose', price)
            
            # คำนวณ % เปลี่ยนแปลง
            change_pct = ((price - prev_close) / prev_close) * 100 if prev_close else 0
            
            current_prices.append(price)
            prices_change.append(change_pct)
            
        df['Price'] = current_prices
        df['Change %'] = prices_change
        
        # คำนวณ P/L
        df['Market Value'] = df['shares'] * df['Price']
        df['Cost Value'] = df['shares'] * df['avg_price']
        df['Unrealized P/L'] = df['Market Value'] - df['Cost Value']
        df['% P/L'] = (df['Unrealized P/L'] / df['Cost Value']) * 100
        
        # 3. ส่งข้อมูลเข้าตาราง AgGrid
        # แปลง DataFrame เป็น List of Dict เพื่อส่งให้ AgGrid
        grid.options['rowData'] = df.to_dict('records')
        grid.update()
        
        # อัพเดทเวลาล่าสุด
        timestamp_label.set_text(f"อัปเดตล่าสุด: {pd.Timestamp.now().strftime('%H:%M:%S')}")
        
    except Exception as e:
        print(f"Update failed: {e}")

# ==========================================
# 🖥️ 3. UI LAYOUT (NiceGUI)
# ==========================================
# ส่วนหัว
with ui.header().classes('bg-slate-900 items-center justify-between'):
    ui.label('🚀 My Port Health (Live)').classes('text-xl font-bold text-white')
    timestamp_label = ui.label('Waiting for update...').classes('text-gray-300 text-sm')

# ตาราง AgGrid
# เราตั้งค่า Column Definition แบบง่ายๆ
grid = ui.aggrid({
    'columnDefs': [
        {'headerName': 'Symbol', 'field': 'symbol', 'pinned': 'left', 'width': 80},
        {'headerName': 'Price', 'field': 'Price', 'valueFormatter': 'x.toFixed(2)', 'width': 90},
        {'headerName': 'Chg %', 'field': 'Change %', 'cellStyle': {'color': 'white'}, 
         'cellClassRules': {
             'text-green-500': 'x > 0', # สีเขียวถ้าบวก
             'text-red-500': 'x < 0'    # สีแดงถ้าลบ
         }, 'valueFormatter': 'x.toFixed(2) + "%"', 'width': 90},
        {'headerName': '% P/L', 'field': '% P/L', 
         'cellClassRules': {
             'bg-green-900 text-green-200': 'x > 0', 
             'bg-red-900 text-red-200': 'x < 0'
         }, 'valueFormatter': 'x.toFixed(2) + "%"', 'width': 100},
        {'headerName': 'Action', 'field': 'Status', 'width': 100} # สมมติว่ามี Column Status จาก Sheets
    ],
    'defaultColDef': {'sortable': True, 'resizable': True},
    'rowData': [],
    'domLayout': 'autoHeight',
}).classes('w-full h-full')

# 🔥 ตั้งเวลาให้รันฟังก์ชัน update_dashboard ทุกๆ 10 วินาที
ui.timer(10.0, update_dashboard)

# สั่งรันครั้งแรกทันทีตอนเปิดเว็บ
app.on_connect(update_dashboard)

ui.run(title='Stock Monitor')