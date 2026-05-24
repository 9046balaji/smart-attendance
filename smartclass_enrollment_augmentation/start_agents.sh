#!/bin/bash
# SmartClass Enrollment Augmentation - Agent Launcher
# Bash script to start both agents in separate terminals

set -e

# Colors
CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
GRAY='\033[0;37m'
NC='\033[0m' # No Color

echo -e "${CYAN}========================================${NC}"
echo -e "${CYAN} SmartClass Agent Launcher${NC}"
echo -e "${CYAN}========================================${NC}"
echo ""

# Check if .env exists
if [ ! -f ".env" ]; then
    echo -e "${YELLOW}⚠️  Warning: .env file not found!${NC}"
    echo -e "${YELLOW}   Creating from .env.example...${NC}"
    cp .env.example .env
    echo -e "${GREEN}   ✓ Created .env file${NC}"
    echo -e "${YELLOW}   Please edit .env to configure API keys if needed${NC}"
    echo ""
fi

# Parse arguments
START_FACE_QUALITY=false
START_ENROLLMENT=false

if [ "$1" == "--face-quality" ] || [ "$1" == "-f" ]; then
    START_FACE_QUALITY=true
elif [ "$1" == "--enrollment" ] || [ "$1" == "-e" ]; then
    START_ENROLLMENT=true
elif [ "$1" == "--both" ] || [ "$1" == "-b" ] || [ -z "$1" ]; then
    START_FACE_QUALITY=true
    START_ENROLLMENT=true
else
    echo "Usage: $0 [--face-quality|-f] [--enrollment|-e] [--both|-b]"
    echo ""
    echo "Options:"
    echo "  --face-quality, -f    Start Face Quality Agent only"
    echo "  --enrollment, -e      Start Enrollment Agent only"
    echo "  --both, -b            Start both agents (default)"
    exit 1
fi

# Function to start an agent
start_agent() {
    local name=$1
    local path=$2
    local port=$3
    
    echo -e "${GREEN}Starting $name...${NC}"
    echo -e "${GRAY}  Path: $path${NC}"
    echo -e "${GRAY}  Port: $port${NC}"
    echo -e "${CYAN}  URL: http://localhost:$port${NC}"
    echo ""
    
    # Detect terminal emulator and start agent
    if command -v gnome-terminal &> /dev/null; then
        gnome-terminal -- bash -c "cd '$path' && python app.py; exec bash"
    elif command -v xterm &> /dev/null; then
        xterm -e "cd '$path' && python app.py; bash" &
    elif command -v konsole &> /dev/null; then
        konsole -e bash -c "cd '$path' && python app.py; exec bash" &
    elif [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        osascript -e "tell app \"Terminal\" to do script \"cd '$path' && python app.py\""
    else
        echo -e "${YELLOW}⚠️  Could not detect terminal emulator${NC}"
        echo -e "${YELLOW}   Please run manually: cd '$path' && python app.py${NC}"
    fi
    
    sleep 2
}

# Start agents
if [ "$START_FACE_QUALITY" = true ]; then
    start_agent "Face Quality Agent" \
                "$(pwd)/agents/smart-attendance-face-quality-agent" \
                7860
fi

if [ "$START_ENROLLMENT" = true ]; then
    start_agent "Student Enrollment Agent" \
                "$(pwd)/agents/student-enrollment-agent" \
                7860
fi

echo -e "${CYAN}========================================${NC}"
echo -e "${GREEN} Agents Started Successfully!${NC}"
echo -e "${CYAN}========================================${NC}"
echo ""
echo -e "${NC}Access the agents at:${NC}"

if [ "$START_FACE_QUALITY" = true ]; then
    echo -e "${CYAN}  • Face Quality Agent: http://localhost:7860${NC}"
    echo -e "${GRAY}    Health Check: http://localhost:8862/health${NC}"
fi

if [ "$START_ENROLLMENT" = true ]; then
    echo -e "${CYAN}  • Enrollment Agent: http://localhost:7860${NC}"
    echo -e "${GRAY}    Health Check: http://localhost:8861/health${NC}"
fi

echo ""
echo -e "${YELLOW}Press Ctrl+C in each terminal to stop the agents${NC}"
echo ""

# Usage examples
echo -e "${NC}Usage Examples:${NC}"
echo -e "${GRAY}  ./start_agents.sh              # Start both agents${NC}"
echo -e "${GRAY}  ./start_agents.sh -f           # Start Face Quality Agent only${NC}"
echo -e "${GRAY}  ./start_agents.sh -e           # Start Enrollment Agent only${NC}"
echo -e "${GRAY}  ./start_agents.sh -b           # Start both agents${NC}"
echo ""
