<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <!-- Control: no import. Proves XSLT works on this firmware at all, so a
       silent slow-path is distinguishable from XSLT being disabled. -->
  <xsl:template match="/">
    <out><xsl:text>TRANSFORMED</xsl:text></out>
  </xsl:template>
</xsl:stylesheet>
