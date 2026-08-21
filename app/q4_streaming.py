"""
Q4: Real-Time Nudge Streaming
Exposes nudges via REST API and Server-Sent Events (SSE)
"""
import json
import logging
from flask import Flask, Response, jsonify
from app.q4_nudge_engine import nudge_engine

logger = logging.getLogger(__name__)
app_q4 = Flask(__name__)

# Store active streams
active_streams = {}

@app_q4.route("/q4/nudges/<call_sid>", methods=["GET"])
def get_nudges(call_sid):
    """GET all nudges for a call (REST API)"""
    nudges = nudge_engine.get_nudges_for_call(call_sid)
    return jsonify({
        "call_sid": call_sid,
        "nudges": nudges,
        "total": len(nudges)
    })

@app_q4.route("/q4/stream-nudges/<call_sid>", methods=["GET"])
def stream_nudges(call_sid):
    """Server-Sent Events stream for real-time nudges"""
    
    def generate():
        """Generator for SSE"""
        # Send initial connection message
        yield f"data: {json.dumps({'type': 'connected', 'call_sid': call_sid})}\n\n"
        
        # Get current nudges and stream them
        nudges = nudge_engine.get_nudges_for_call(call_sid)
        for nudge in nudges:
            yield f"data: {json.dumps(nudge)}\n\n"
        
        # Mark this stream as active
        active_streams[call_sid] = True
        logger.info(f"Stream opened for {call_sid}")
        
        # Keep alive
        try:
            import time
            while active_streams.get(call_sid):
                time.sleep(1)
        except GeneratorExit:
            logger.info(f"Stream closed for {call_sid}")
            active_streams.pop(call_sid, None)
    
    return Response(generate(), mimetype="text/event-stream")

@app_q4.route("/q4/push-nudge/<call_sid>", methods=["POST"])
def push_nudge(call_sid):
    """
    For testing: Manually push a nudge for a call
    Usage: POST /q4/push-nudge/call_123 with JSON:
    {
      "signal": "missed_cross_sell",
      "nudge": "Suggest multi-vehicle cover",
      "priority": "high"
    }
    """
    from flask import request
    data = request.get_json()
    
    nudge = {
        "id": f"{call_sid}_{data['signal']}",
        "signal": data["signal"],
        "nudge": data.get("nudge", ""),
        "priority": data.get("priority", "medium"),
        "timestamp": json.dumps({"now": True}),
        "actionable": True
    }
    
    # Store in engine history
    if call_sid not in nudge_engine.nudges_history:
        nudge_engine.nudges_history[call_sid] = []
    nudge_engine.nudges_history[call_sid].append(nudge)
    
    return jsonify({"status": "ok", "nudge": nudge})

@app_q4.route("/q4/demo", methods=["GET"])
def demo_dashboard():
    """Simple HTML demo dashboard"""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Q4 Real-Time Nudges Demo</title>
        <style>
            body { font-family: Arial; padding: 20px; background: #f5f5f5; }
            .container { max-width: 1000px; margin: auto; }
            h1 { color: #333; }
            .nudges { display: flex; flex-direction: column; gap: 10px; }
            .nudge {
                padding: 15px;
                border-radius: 8px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
                animation: slideIn 0.5s ease;
            }
            .nudge.critical { background: #ff6b6b; color: white; }
            .nudge.high { background: #ffc107; color: black; }
            .nudge.medium { background: #17a2b8; color: white; }
            @keyframes slideIn {
                from { opacity: 0; transform: translateY(-10px); }
                to { opacity: 1; transform: translateY(0); }
            }
            .info { background: white; padding: 15px; border-radius: 8px; margin-bottom: 20px; }
            input { padding: 10px; width: 300px; }
            button { padding: 10px 20px; background: #007bff; color: white; border: none; border-radius: 5px; cursor: pointer; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🎯 Q4 Real-Time Nudge Dashboard</h1>
            
            <div class="info">
                <p>Testing the real-time nudge system. Enter a call SID and watch nudges appear in real-time.</p>
                <input type="text" id="callSid" placeholder="Enter Call SID (e.g., call_12345)" value="demo_call_001">
                <button onclick="startStreaming()">Start Streaming Nudges</button>
                <button onclick="testNudge()">Test Nudge</button>
            </div>
            
            <h2>Live Nudges</h2>
            <div id="nudges" class="nudges"></div>
        </div>
        
        <script>
            function startStreaming() {
                const callSid = document.getElementById('callSid').value;
                const eventSource = new EventSource(`/q4/stream-nudges/${callSid}`);
                
                eventSource.onmessage = (event) => {
                    const nudge = JSON.parse(event.data);
                    if (nudge.type === 'connected') {
                        console.log('Connected to stream:', callSid);
                        return;
                    }
                    
                    const container = document.getElementById('nudges');
                    const div = document.createElement('div');
                    div.className = `nudge ${nudge.priority}`;
                    div.innerHTML = `
                        <strong>${nudge.signal}</strong>
                        <p>${nudge.nudge}</p>
                        <small>Confidence: ${nudge.confidence}% | ${new Date(nudge.timestamp).toLocaleTimeString()}</small>
                    `;
                    container.insertBefore(div, container.firstChild);
                };
                
                eventSource.onerror = () => {
                    console.error('Stream error');
                    eventSource.close();
                };
            }
            
            function testNudge() {
                const callSid = document.getElementById('callSid').value;
                const testNudges = [
                    { signal: 'missed_cross_sell', nudge: '💡 Suggest multi-vehicle insurance cover', priority: 'high' },
                    { signal: 'compliance_gap', nudge: '⚠️ Missing risk disclosure mention', priority: 'critical' },
                    { signal: 'rising_frustration', nudge: '😟 Customer seems frustrated', priority: 'high' }
                ];
                
                const random = testNudges[Math.floor(Math.random() * testNudges.length)];
                
                fetch(`/q4/push-nudge/${callSid}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(random)
                }).then(() => {
                    console.log('Test nudge sent');
                    startStreaming();
                });
            }
        </script>
    </body>
    </html>
    """

if __name__ == "__main__":
    app_q4.run(debug=True, port=5003)