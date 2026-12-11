; ---- 100184E0 ----
?_2821:
    mov ecx, dword [esp+4H]
    mov al, byte [ecx+2H]
    cmp al, 6
    jz ?_2822
    cmp al, 7
    jz ?_2822
    cmp al, 5
    jnz ?_2823
?_2822: mov ax, word [ecx+50H]
    test ah, 0FFFFFF80H
    jz ?_2823
    and eax, 0FH
    test eax, eax
    jl ?_2823
    cmp eax, 16
    jge ?_2823
    lea ecx, [eax*8]
    sub ecx, eax
    lea ecx, [ecx+ecx*2]
    lea edx, [eax+ecx*2]
    lea eax, [?_5656+edx*4]
    ret
