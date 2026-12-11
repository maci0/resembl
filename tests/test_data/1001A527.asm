; ---- 1001A527 ----
?_3071:
    push dword [esp+4H]
    call ?_3589
    test eax, eax
    pop ecx
    jz ?_3072
    push eax
    call ?_3584
    pop ecx
    ret
