; ---- 10019BF1 ----
?_2969:
    and esi, 0FFFFH
    lea eax, [esi+esi*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    cmp word [?_5632+eax*4], -1
    lea eax, [?_5632+eax*4]
    jnz ?_2970
    or eax, 0FFFFFFFFH
    pop esi
    ret
