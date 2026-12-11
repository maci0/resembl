; ---- 1000B83B ----
?_1222:
    lea eax, [ecx+ecx*2]
    mov ecx, dword [esp+4H]
    mov dword [?_5701+eax*8], ecx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
?_1223: mov ecx, 41
    mov eax, ?_5749
?_1224: cmp byte [eax], 39
    jz ?_1225
    sub eax, 24
    dec ecx
    cmp eax, ?_5702
    jnz ?_1224
    ret
