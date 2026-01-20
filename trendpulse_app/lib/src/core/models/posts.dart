import 'post_item.dart';

class PostsPage {
  PostsPage({
    required this.page,
    required this.pageSize,
    required this.total,
    required this.items,
  });

  final int page;
  final int pageSize;
  final int total;
  final List<PostItem> items;

  factory PostsPage.fromJson(Map<String, dynamic> json) {
    return PostsPage(
      page: json['page'] as int,
      pageSize: json['page_size'] as int,
      total: json['total'] as int,
      items: (json['items'] as List<dynamic>)
          .map((e) => PostItem.fromJson(e as Map<String, dynamic>))
          .toList(growable: false),
    );
  }
}

