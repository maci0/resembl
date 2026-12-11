; ---- 10018150 ----
?_2770:
    mov eax, dword [esp+4H]
    dec eax
    cmp eax, 25
    ja ?_2772
    xor ecx, ecx
    mov cl, byte [?_2774+eax]
    jmp near [?_2773+ecx*4]
?_2771: xor eax, eax
    ret
