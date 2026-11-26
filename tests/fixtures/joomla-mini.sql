-- Synthetic Joomla dump for joomla-to-wordpress-migrator tests.
-- No real people, hosts, or site content.

CREATE TABLE `abc_users` (
  `id` int(11) NOT NULL,
  `name` varchar(400) NOT NULL,
  `username` varchar(150) NOT NULL,
  `email` varchar(100) NOT NULL,
  `registerDate` datetime NOT NULL
);

INSERT INTO `abc_users` VALUES
(42,'Fixture Author','fixture-author','secret-mailbox@example.com','2020-01-15 09:00:00');

CREATE TABLE `abc_categories` (
  `id` int(11) NOT NULL,
  `parent_id` int(11) NOT NULL,
  `lft` int(11) NOT NULL,
  `level` int(11) NOT NULL,
  `path` varchar(400) NOT NULL,
  `extension` varchar(50) NOT NULL,
  `title` varchar(255) NOT NULL,
  `alias` varchar(400) NOT NULL,
  `description` mediumtext,
  `published` int(11) NOT NULL
);

INSERT INTO `abc_categories` VALUES
(1,0,0,0,'','system','ROOT','root','',1),
(2,1,1,1,'uncategorised','com_content','Uncategorised','uncategorised','The default category.',1),
(10,1,3,1,'blog','com_content','Blog','blog','Blog posts.',1),
(11,10,4,2,'blog/topics','com_content','Topics','topics','A nested category.',1),
(99,1,20,1,'trashed-sample','com_content','Trashed Sample','trashed-sample','',-2);

CREATE TABLE `abc_content` (
  `id` int(11) NOT NULL,
  `title` varchar(255) NOT NULL,
  `alias` varchar(400) NOT NULL,
  `introtext` mediumtext,
  `fulltext` mediumtext,
  `state` int(11) NOT NULL,
  `catid` int(11) NOT NULL,
  `created` datetime NOT NULL,
  `created_by` int(11) NOT NULL,
  `modified` datetime NOT NULL,
  `images` text,
  `metadesc` varchar(1024) NOT NULL,
  `metakey` varchar(1024) NOT NULL,
  `hits` int(11) NOT NULL
);

INSERT INTO `abc_content` VALUES
(21,'Hello Fixture','hello-fixture','<p>Intro with a picture <img src=\"images/logo.png\" alt=\"logo\" /> and a link to <a href=\"https://www.example.com/index.php/contact/about\">About</a>.</p>','<p>The rest of the article with <img src=\"https://www.example.com/images/posts/hello.png\" alt=\"hello\" />.</p>',1,10,'2020-02-01 10:00:00',42,'2020-02-02 11:00:00','{\"image_intro\":\"images/posts/hello.png#joomlaImage://local-images/posts/hello.png?width=1&height=1\",\"image_intro_alt\":\"\",\"image_fulltext\":\"\",\"image_fulltext_alt\":\"\"}','A hello article.','hello,fixture',12),
(22,'Nested Fixture','nested-fixture','<p>A post in the nested category.</p>','',1,11,'2020-03-01 10:00:00',42,'2020-03-01 10:00:00','{}','','',3),
(23,'About the Fixture','about','<p>This article is linked from the menu, so it should become a page.</p>','',1,2,'2020-04-01 10:00:00',42,'2020-04-01 10:00:00','{}','','',1),
(24,'Draft Fixture','draft-fixture','<p>Unpublished, must not be imported.</p>','',0,10,'2020-05-01 10:00:00',42,'2020-05-01 10:00:00','{}','','',0);

CREATE TABLE `abc_tags` (
  `id` int(11) NOT NULL,
  `title` varchar(255) NOT NULL,
  `alias` varchar(400) NOT NULL,
  `description` mediumtext
);

INSERT INTO `abc_tags` VALUES
(1,'ROOT','root',''),
(2,'Alpha','alpha','The alpha tag.'),
(3,'Beta','beta',''),
(4,'Unused','unused','No posts use this tag.');

CREATE TABLE `abc_contentitem_tag_map` (
  `type_alias` varchar(255) NOT NULL,
  `content_item_id` int(11) NOT NULL,
  `tag_id` int(11) NOT NULL
);

INSERT INTO `abc_contentitem_tag_map` VALUES
('com_content.article',21,2),
('com_content.article',21,3),
('com_content.article',22,2);

CREATE TABLE `abc_menu` (
  `id` int(11) NOT NULL,
  `menutype` varchar(24) NOT NULL,
  `title` varchar(255) NOT NULL,
  `alias` varchar(400) NOT NULL,
  `path` varchar(400) NOT NULL,
  `link` varchar(1024) NOT NULL,
  `type` varchar(50) NOT NULL,
  `published` int(11) NOT NULL,
  `parent_id` int(11) NOT NULL,
  `level` int(11) NOT NULL,
  `lft` int(11) NOT NULL,
  `home` int(11) NOT NULL,
  `client_id` int(11) NOT NULL,
  `params` text
);

INSERT INTO `abc_menu` VALUES
(1,'','Menu_Item_Root','root','','','',1,0,0,0,0,0,''),
(101,'main','Home','homepage','homepage','index.php?option=com_content&view=featured','component',1,1,1,1,1,0,'{\"num_intro_articles\":\"20\"}'),
(102,'main','Home Alias','home','home','index.php?Itemid=','alias',1,1,1,3,0,0,'{\"aliasoptions\":\"101\"}'),
(103,'main','Blog','blog','blog','index.php?option=com_content&view=category&layout=blog&id=10','component',1,1,1,5,0,0,'{}'),
(104,'main','Topics','topics','blog/topics','index.php?option=com_content&view=category&layout=blog&id=11','component',1,103,2,6,0,0,'{}'),
(105,'main','Contact','contact','contact','index.php?option=com_contact&view=contact&id=5','component',1,1,1,8,0,0,'{}'),
(106,'main','About','about','contact/about','index.php?option=com_content&view=article&id=23','component',1,105,2,9,0,0,'{}'),
(107,'main','Contact Us','contact-us','contact/contact-us','index.php?option=com_contact&view=contact&id=5','component',1,105,2,11,0,0,'{}'),
(201,'usermenu','Your Profile','your-profile','your-profile','index.php?option=com_users&view=profile','component',1,1,1,20,0,0,'{}');

CREATE TABLE `abc_contact_details` (
  `id` int(11) NOT NULL,
  `name` varchar(255) NOT NULL,
  `alias` varchar(400) NOT NULL,
  `email_to` varchar(255) NOT NULL,
  `image` varchar(255) DEFAULT NULL,
  `suburb` varchar(100) DEFAULT NULL,
  `state` varchar(100) DEFAULT NULL,
  `country` varchar(100) DEFAULT NULL,
  `telephone` varchar(100) DEFAULT NULL,
  `misc` mediumtext,
  `published` int(11) NOT NULL,
  `created` datetime DEFAULT NULL,
  `modified` datetime DEFAULT NULL
);

INSERT INTO `abc_contact_details` VALUES
(5,'Fixture Contact','contact-us','hidden-recipient@example.com','images/logo.png','Exampleville','EX','Exampleland','+1 555 0100','<p>Fixture miscellaneous note.</p>',1,'2020-01-01 00:00:00','2020-01-01 00:00:00');

CREATE TABLE `abc_modules` (
  `id` int(11) NOT NULL,
  `title` varchar(100) NOT NULL,
  `module` varchar(50) NOT NULL,
  `position` varchar(50) NOT NULL,
  `published` int(11) NOT NULL,
  `params` text
);

INSERT INTO `abc_modules` VALUES
(7,'Example Feed','mod_feed','sidebar',1,'{\"rssurl\":\"https://example.com/feed.xml\",\"rssitems\":5}'),
(8,'Unpositioned Feed','mod_feed','',1,'{\"rssurl\":\"https://example.com/other.xml\",\"rssitems\":3}'),
(9,'Unpublished Feed','mod_feed','sidebar',0,'{\"rssurl\":\"https://example.com/old.xml\",\"rssitems\":3}'),
(10,'Custom HTML','mod_custom','sidebar',1,'{\"html\":\"<p>Custom</p>\"}');

CREATE TABLE `abc_extensions` (
  `extension_id` int(11) NOT NULL,
  `name` varchar(100) NOT NULL,
  `type` varchar(50) NOT NULL,
  `element` varchar(100) NOT NULL
);

INSERT INTO `abc_extensions` VALUES
(1,'com_content','component','com_content');
