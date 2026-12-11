; ---- 1002168A ----
?_4456:
    mov eax, dword [esp+4H]
    xor ecx, ecx
?_4457: cmp dword [eax], 0
    jnz ?_4458
    inc ecx
    add eax, 4
    cmp ecx, 3
    jl ?_4457
    push 1
    pop eax
    ret
