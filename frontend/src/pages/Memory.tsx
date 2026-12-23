import { useEffect, useState } from "react";
import { Database, Upload, Search, Trash2, FileText, Loader2 } from "lucide-react";
import { api, type MemoryDocument, type SearchResult } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";

export function MemoryPage() {
  const [documents, setDocuments] = useState<MemoryDocument[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [newText, setNewText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isSearching, setIsSearching] = useState(false);

  useEffect(() => {
    loadDocuments();
  }, []);

  const loadDocuments = async () => {
    try {
      const data = await api.memory.listDocuments();
      setDocuments(data.documents);
    } catch (error) {
      console.error("Failed to load documents:", error);
    }
  };

  const handleAddText = async () => {
    if (!newText.trim()) return;
    setIsLoading(true);
    try {
      await api.memory.add(newText);
      setNewText("");
      loadDocuments();
    } catch (error) {
      console.error("Failed to add text:", error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsLoading(true);
    try {
      await api.memory.upload(file);
      loadDocuments();
    } catch (error) {
      console.error("Failed to upload file:", error);
      alert(`Import impossible : ${error instanceof Error ? error.message : error}`);
    } finally {
      setIsLoading(false);
      e.target.value = "";
    }
  };

  const handleSearch = async () => {
    if (!searchQuery.trim()) return;
    setIsSearching(true);
    try {
      const data = await api.memory.search(searchQuery, 5);
      setSearchResults(data.results);
    } catch (error) {
      console.error("Failed to search:", error);
    } finally {
      setIsSearching(false);
    }
  };

  const handleDeleteCollection = async () => {
    if (!confirm("Are you sure you want to delete all documents?")) return;
    try {
      await api.memory.deleteCollection("default");
      loadDocuments();
    } catch (error) {
      console.error("Failed to delete collection:", error);
    }
  };

  return (
    <div className="p-6 h-full overflow-auto">
      <div className="max-w-4xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <Database className="h-6 w-6" />
              Memory / RAG
            </h1>
            <p className="text-muted-foreground">
              Manage your knowledge base for retrieval-augmented generation
            </p>
          </div>
          <Button variant="destructive" onClick={handleDeleteCollection} className="gap-2">
            <Trash2 className="h-4 w-4" />
            Clear All
          </Button>
        </div>

        <Tabs defaultValue="documents">
          <TabsList className="mb-4">
            <TabsTrigger value="documents">Documents ({documents.length})</TabsTrigger>
            <TabsTrigger value="add">Add Content</TabsTrigger>
            <TabsTrigger value="search">Search</TabsTrigger>
          </TabsList>

          <TabsContent value="documents">
            <Card>
              <CardHeader>
                <CardTitle>Indexed Documents</CardTitle>
              </CardHeader>
              <CardContent>
                {documents.length === 0 ? (
                  <div className="text-center py-8 text-muted-foreground">
                    <FileText className="h-12 w-12 mx-auto mb-4 opacity-50" />
                    <p>No documents indexed yet</p>
                    <p className="text-sm">Add content using the "Add Content" tab</p>
                  </div>
                ) : (
                  <ScrollArea className="h-[400px]">
                    <div className="space-y-3">
                      {documents.map((doc) => (
                        <div
                          key={doc.id}
                          className="p-3 rounded-md border bg-muted/30"
                        >
                          <p className="text-sm">{doc.content}</p>
                          {doc.metadata && Object.keys(doc.metadata).length > 0 && (
                            <div className="flex gap-2 mt-2">
                              {Object.entries(doc.metadata).map(([key, value]) => (
                                <Badge key={key} variant="outline" className="text-xs">
                                  {key}: {String(value)}
                                </Badge>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </ScrollArea>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="add">
            <div className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle>Add Text</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Textarea
                    value={newText}
                    onChange={(e) => setNewText(e.target.value)}
                    placeholder="Enter text to add to the knowledge base..."
                    className="min-h-[150px]"
                  />
                  <Button
                    onClick={handleAddText}
                    disabled={!newText.trim() || isLoading}
                    className="gap-2"
                  >
                    {isLoading ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Database className="h-4 w-4" />
                    )}
                    Add to Memory
                  </Button>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Upload File</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="border-2 border-dashed rounded-lg p-8 text-center">
                    <Upload className="h-8 w-8 mx-auto mb-4 text-muted-foreground" />
                    <p className="text-sm text-muted-foreground mb-4">
                      Upload a text file to index
                    </p>
                    <Input
                      type="file"
                      accept=".txt,.md,.json,.csv"
                      onChange={handleFileUpload}
                      disabled={isLoading}
                      className="max-w-xs mx-auto"
                    />
                  </div>
                </CardContent>
              </Card>
            </div>
          </TabsContent>

          <TabsContent value="search">
            <Card>
              <CardHeader>
                <CardTitle>Search Memory</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex gap-2">
                  <Input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search the knowledge base..."
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                  />
                  <Button
                    onClick={handleSearch}
                    disabled={!searchQuery.trim() || isSearching}
                    className="gap-2"
                  >
                    {isSearching ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Search className="h-4 w-4" />
                    )}
                    Search
                  </Button>
                </div>

                {searchResults.length > 0 && (
                  <div className="space-y-3 mt-4">
                    <h3 className="font-medium">Results ({searchResults.length})</h3>
                    {searchResults.map((result, index) => (
                      <div
                        key={index}
                        className="p-3 rounded-md border bg-muted/30"
                      >
                        <div className="flex justify-between items-start mb-2">
                          <Badge variant="secondary">
                            Score: {result.score.toFixed(4)}
                          </Badge>
                        </div>
                        <p className="text-sm">{result.content}</p>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
