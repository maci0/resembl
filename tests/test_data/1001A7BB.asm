; ---- 1001A7BB ----
?_3105:
    cmp ecx, 188
    jc ?_3106
    cmp ecx, 202
    ja ?_3106
    call ?_3107
    mov dword [eax], 8
    pop esi
    ret
