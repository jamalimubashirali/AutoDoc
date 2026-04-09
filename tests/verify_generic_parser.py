from autodoc.parser.generic_parser import extract_generic_symbols

def test_java_extraction():
    source = """
    public class AdminAgentService {
        private final String secret;
        
        public void processRequest(String req) {
            // body
        }
        
        protected int calculateSum(int a, int b) {
            return a + b;
        }
    }
    """
    symbols = extract_generic_symbols(source, "AdminAgentService.java")
    for s in symbols:
        print(f"Java: Found {s.type} {s.name} at line {s.line_start}")
    
    assert any(s.name == "AdminAgentService" and s.type == "class" for s in symbols)
    assert any(s.name == "processRequest" and s.type == "method" for s in symbols)

def test_ts_extraction():
    source = """
    export class AIChatPage extends React.Component {
        render() { return null; }
    }
    
    export async function sendMessage(msg: string) {
        // body
    }
    
    export const handleResponse = (res: any) => {
        // body
    }
    """
    symbols = extract_generic_symbols(source, "AIChatPage.tsx")
    for s in symbols:
        print(f"TS: Found {s.type} {s.name} at line {s.line_start}")
        
    assert any(s.name == "AIChatPage" and s.type == "class" for s in symbols)
    assert any(s.name == "sendMessage" and s.type == "function" for s in symbols)
    assert any(s.name == "handleResponse" and s.type == "function" for s in symbols)

if __name__ == "__main__":
    print("Running Java extraction test...")
    test_java_extraction()
    print("\nRunning TS extraction test...")
    test_ts_extraction()
    print("\nExtraction tests PASSED!")
