; ---- 10021F3D ----
?_4558:
    push edi
    push 64
    pop ecx
    xor eax, eax
    mov edi, ?_5795
    rep stosd
    stosb
    xor eax, eax
    mov edi, ?_5792
    mov dword [?_5791], eax
    mov dword [?_5793], eax
    mov dword [?_5797], eax
    stosd
    stosd
    stosd
    pop edi
    ret
