<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <!-- Same stall, xsl:include path instead of xsl:import. libxslt resolves
       includes through a different code path but the same partial-tree compile
       window exists in 616. -->
  <xsl:include href="/slow/xsl?delay=4&amp;m=include"/>
  <xsl:template match="/">
    <out><xsl:text>TRANSFORMED</xsl:text></out>
  </xsl:template>
</xsl:stylesheet>
