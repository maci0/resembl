; ---- 100035E3 ----
?_0264:
    mov eax, dword [?_5512]
    test eax, eax
    jz ?_0266
    mov esi, dword [esp+8H]
    test al, 0DH
    jz ?_0265
    push esi
    push ?_5111
    push ?_5787
    call ?_3039
    mov eax, dword [?_5512]
    push 1
    push eax
    push ?_5787
    call ?_0154
    mov eax, dword [?_5512]
    add esp, 24
?_0265: test al, 02H
    jz ?_0266
    push 4144
    push ?_5110
    push esi
    push 0
    call near [imp_MessageBoxA]
?_0266: pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
