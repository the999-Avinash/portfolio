import SwiftUI
import Foundation

struct Snapshot: Codable, Identifiable {
    let snapshot_id: String
    let name: String
    let files: Int
    let chunks: Int
    var id: String { snapshot_id }
}
struct Usage: Codable { let used: Int; let limit: Int; let remaining: Int }
struct Health: Codable { let status: String; let version: String }
struct Review: Codable {
    let run_id: String
    let state: String
    let summary: String
}
struct ReviewRequest: Encodable { let snapshot_id: String; let query: String; let use_llm = false; let use_embeddings = false }
struct Decision: Encodable { let approve: Bool }

enum ClientError: LocalizedError {
    case failed(Int)
    var errorDescription: String? {
        switch self { case .failed(let code): return "Server returned HTTP \(code)." }
    }
}
struct NexusClient {
    static let base = URL(string: "https://nexus-ai-avinash-beta.onrender.com")!
    let token: String
    func request<T: Decodable>(_ path: String, method: String = "GET", body: Data? = nil) async throws -> T {
        let url = Self.base.appendingPathComponent(path)
        var req = URLRequest(url: url)
        req.httpMethod = method
        req.timeoutInterval = 90
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if !token.isEmpty { req.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
        if let body { req.httpBody = body; req.setValue("application/json", forHTTPHeaderField: "Content-Type") }
        let (data,response) = try await URLSession.shared.data(for: req)
        guard let http=response as? HTTPURLResponse else { throw ClientError.failed(0) }
        guard (200...299).contains(http.statusCode) else { throw ClientError.failed(http.statusCode) }
        return try JSONDecoder().decode(T.self, from: data)
    }
    func review(_ id: String, query: String) async throws -> Review {
        try await request("reviews",method:"POST",body:JSONEncoder().encode(ReviewRequest(snapshot_id:id,query:query)))
    }
    func decide(_ id: String, approve: Bool) async throws -> Review {
        try await request("reviews/\(id)/decision",method:"POST",body:JSONEncoder().encode(Decision(approve:approve)))
    }
}

@MainActor
struct WorkspaceView: View {
    @State private var token = ""
    @State private var snapshots: [Snapshot] = []
    @State private var selected = ""
    @State private var query = ""
    @State private var report: Review?
    @State private var status = "Enter your workspace access token."
    @State private var busy = false
    var body: some View {
        NavigationStack {
            Form {
                Section("Workspace access") {
                    SecureField("Bearer token", text: $token)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .disabled(busy)
                        .onChange(of: token) { _,_ in snapshots=[];selected="";report=nil;status="Token changed. Connect again." }
                    Button("Connect") { Task { await connect() } }.disabled(token.isEmpty || busy)
                    Text(status).font(.footnote).foregroundStyle(.secondary)
                }
                Section("Existing indexed project") {
                    Picker("Snapshot",selection:$selected) {
                        Text("Select project").tag("")
                        ForEach(snapshots) { s in Text(s.name).tag(s.snapshot_id) }
                    }.disabled(busy)
                    TextField("Engineering question",text:$query,axis:.vertical)
                    Button("Run local review") { Task { await review() } }
                        .disabled(busy || selected.isEmpty || query.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
                }
                if let report {
                    Section("Review result") {
                        Text(report.state.replacingOccurrences(of:"_",with:" ").capitalized)
                            .font(.headline)
                        Text(report.summary)
                        if report.state == "awaiting_review" {
                            Button("Approve report") { Task { await decide(true) } }.disabled(busy)
                            Button("Reject report",role:.destructive) { Task { await decide(false) } }.disabled(busy)
                        }
                    }
                }
                Section("Beta limitations") { Text("Read-only client. No automatic source edits or remote AI. Access token stays in memory.") }
            }
            .navigationTitle("NEXUS AI")
            .overlay { if busy { ProgressView().padding().background(.regularMaterial,in:RoundedRectangle(cornerRadius:12)) } }
        }
    }
    private func connect() async {
        busy=true;defer{busy=false}
        do {
            let c=NexusClient(token:token)
            let health:Health=try await c.request("health")
            let usage:Usage=try await c.request("usage")
            snapshots=try await c.request("snapshots")
            selected="";report=nil
            status="v\(health.version) · \(usage.remaining) reviews remaining"
        } catch { snapshots=[];selected="";report=nil;status=error.localizedDescription }
    }
    private func review() async {
        busy=true;defer{busy=false}
        do { report=try await NexusClient(token:token).review(selected,query:query);status="Review ready." }
        catch { status=error.localizedDescription }
    }
    private func decide(_ approve:Bool) async {
        guard let id=report?.run_id else{return}
        busy=true;defer{busy=false}
        do { report=try await NexusClient(token:token).decide(id,approve:approve);status="Decision saved." }
        catch { status=error.localizedDescription }
    }
}

@main struct NexusApp: App {
    var body: some Scene { WindowGroup { WorkspaceView() } }
}
